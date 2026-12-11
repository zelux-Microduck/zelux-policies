"""CPU-only HD1910 closed-loop experiment. Never opens a motor bus.

Use MuJoCo 3.3.7, onnxruntime 1.23.2, numpy and the numpy API of Rhoban/bam
at 62bd8ce12154340be97e06f7f41a0ca8f116d967 (put its checkout on PYTHONPATH).
Pass robot_allcollisions_backlash.xml from the training revision in the walk
manifest. Its assets/ directory must be alongside it. Example:

    python tools/rehearse_ground_recovery.py /path/to/robot_allcollisions_backlash.xml

Simulates the exported actor and execution filter. It does not emulate UART,
IMU latency, the robotd state machine, actuator heating or a physical operator.
Results are printed as JSON, grouped by initial posture and seed.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

import mujoco as mj
import numpy as np
import onnxruntime as ort
from bam.model import load_model_from_dict


ROOT = Path(__file__).resolve().parents[1]
XML_SHA256_LF = "ccee92e435e39eefc64ee99745823751492ae7f948d835c89701710717e71de8"
# Gravity (unit vector, expressed in the body): +X beak, +Y left, +Z up.
DOWN = {"prone": [1, 0, 0], "supine": [-1, 0, 0], "left_side": [0, 1, 0], "right_side": [0, -1, 0]}


def load_model(xml, contract):
    spec = mj.MjSpec.from_file(str(xml))
    limit = contract["training_physics"]["actuators"][0]["runtime_properties"]["compiled_force_limit_nm"]
    for actuator in spec.actuators:
        actuator.set_to_motor()
        actuator.ctrllimited = False
        actuator.forcelimited = True
        actuator.forcerange = [-limit, limit]
    spec.worldbody.add_geom(name="floor", type=mj.mjtGeom.mjGEOM_PLANE, size=[0, 0, .05])
    m = spec.compile()
    physics = contract["training_physics"]["simulation"]["mujoco"]
    m.opt.timestep = physics["timestep"]
    m.opt.iterations = physics["iterations"]
    m.opt.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
    m.opt.gravity[:] = physics["gravity"]
    snapshot = contract["model"]
    # The training export adjusts the stock robot's mass and principal inertia.
    for b in snapshot["bodies"]:
        body = m.body(b["name"])
        body.mass[:] = b["mass_kg"]
        for attr in ["pos", "quat", "ipos", "iquat", "inertia"]:
            getattr(body, attr)[:] = b[attr]
    actual = [i for i in range(m.ngeom) if m.geom_bodyid[i] != 0]
    for i, row in zip(actual, snapshot["entity_compiled"]["geoms"], strict=True):
        for attr in ("friction", "condim", "contype", "conaffinity", "solimp", "solref"):
            getattr(m, "geom_" + attr)[i] = row[attr]
    for foot in ("left_foot_collision", "right_foot_collision"):
        m.geom(foot).priority[:] = 1
    for row in snapshot["entity_compiled"]["joints"]:
        joint = m.joint(row["joint"])
        idx = joint.dofadr[0]
        for attr in ("damping", "armature", "frictionloss"):
            getattr(m, "dof_" + attr)[idx] = row[attr]
    if not np.isclose(m.body_mass.sum(), snapshot["total_mass_kg"]):
        raise ValueError("training and simulated masses differ")
    return m


class Trial:
    def __init__(self, xml, contract, profile, session, seed, *, pace_ground_targets=True):
        self.m = load_model(xml, contract)
        self.d = mj.MjData(self.m)
        mj.mj_setConst(self.m, self.d)
        self.session = session
        self.rng = np.random.default_rng(seed)
        self.home = np.array(profile["home_rad"])
        self.hz = profile["control_hz"]
        self.pace_ground_targets = pace_ground_targets
        self.substeps = round(1 / (self.hz * self.m.opt.timestep))
        self.names = names = profile["joint_order"]
        self.alpha = np.array([profile["head_lowpass"] if name.startswith(("neck_", "head_"))
                               else profile["legs_lowpass"] for name in names])
        self.scale = profile["action_scale"]
        self.max_forward = profile["trial_command_limits"]["twist"][0]
        ids = [self.m.joint(name).id for name in names]
        # Same model limits as Hd1910JointLimits with no per-board measured overrides.
        self.ranges = self.m.jnt_range[ids].T
        self.angle_per_step = 2 * np.pi / 4096
        self.min_step = np.ceil(self.ranges[0] / self.angle_per_step)
        self.max_step = np.floor(self.ranges[1] / self.angle_per_step)
        backlash = [self.m.joint(f"passive_{name}_backlash").id for name in names]
        self.q = self.m.jnt_qposadr[ids]
        self.v = self.m.jnt_dofadr[ids]
        self.play_q = self.m.jnt_qposadr[backlash]
        self.play_v = self.m.jnt_dofadr[backlash]
        self.a = [self.m.actuator(name).id for name in names]
        self.legs = [i for i, name in enumerate(names) if name.startswith(("left_", "right_"))]
        self.m.dof_solref[self.v] = [-50000, -200]
        self.m.dof_solimp[self.v] = [.99, .9999, .001, .5, 2]
        self.feet = [self.m.geom(n + "_foot_collision").id for n in ("left", "right")]
        self.floor = self.m.geom("floor").id
        self.trunk = self.m.body("trunk_base").id
        motor = contract["training_physics"]["actuators"][0]
        self.bam = load_model_from_dict(motor["parameter_file"]["data"].copy())
        self.bam.actuator.kp = profile["firmware_p_raw"]
        self.bam.actuator.vin = float(np.mean(motor["vin_range"]))
        self.command_delay = (motor["delay_min_lag"] + motor["delay_max_lag"]) // 2
        self.last_action = np.zeros(14)
        self.clip_frames = 0

    def position(self):
        return self.d.qpos[self.q] + self.d.qpos[self.play_q]

    def velocity(self):
        return self.d.qvel[self.v] + self.d.qvel[self.play_v]

    def gravity(self):
        return -self.d.xmat[self.trunk].reshape(3, 3)[2]

    def encode(self, target):
        bounded = np.clip(target, *self.ranges)
        # The bus rounds the limited goal to the nearest 12-bit tick; endpoints round inward.
        ticks = np.sign(bounded) * np.floor(np.abs(bounded) / self.angle_per_step + .5)
        return np.clip(ticks, self.min_step, self.max_step) * self.angle_per_step

    def advance(self, target, enable):
        m, d = self.m, self.d
        issued = self.encode(target)
        self.last_issued = issued
        self.clip_frames += int(enable and np.any((target < self.ranges[0]) | (target > self.ranges[1])))
        for _ in range(self.substeps):
            self.queue.append(issued)
            motor = self.bam.actuator
            q, v = self.position(), d.qvel[self.v]
            volts = motor.compute_control(self.queue[0], q, v, m.opt.timestep)
            d.ctrl[self.a] = motor.compute_torque(volts, enable, q, v)
            friction_rows = d.efc_type == mj.mjtConstraint.mjCNSTR_FRICTION_DOF
            friction = np.bincount(d.efc_id[friction_rows], weights=d.efc_force[friction_rows], minlength=m.nv)
            load = (d.qfrc_constraint - d.qfrc_bias - friction)[self.v]
            loss, viscous = self.bam.compute_frictions(d.qfrc_actuator[self.v], load, v)
            m.dof_frictionloss[self.v] = loss
            m.dof_damping[self.v] = viscous
            mj.mj_step(m, d)
        mj.mj_forward(m, d)
        return issued

    def reset(self, pose):
        d, m = self.d, self.m
        # A small seeded perturbation to the joints distinguishes repeat trials.
        d.qpos[self.q] = self.home + self.rng.uniform(-.04, .04, 14)
        if pose in DOWN:
            x, y, _ = DOWN[pose]
            d.qpos[3:7] = np.array([1., -y, x, 0]) / np.sqrt(2)
        mj.mj_forward(m, d)
        low = []
        for i in range(m.ngeom):
            if i == self.floor or not (m.geom_contype[i] & m.geom_conaffinity[self.floor]
                                       or m.geom_conaffinity[i] & m.geom_contype[self.floor]):
                continue
            mesh = m.mesh(m.geom_dataid[i])
            z = (m.mesh_vert[mesh.vertadr[0]:mesh.vertadr[0]+mesh.vertnum[0]] @
                 d.geom_xmat[i].reshape(3, 3)[2]) + d.geom_xpos[i, 2]
            low.append(z.min())
        d.qpos[2] += .001 - min(low)
        self.filtered = self.position()
        self.bam.actuator.q_target_smooth = self.filtered.copy()
        self.queue = deque([self.filtered] * (self.command_delay+1), maxlen=self.command_delay+1)
        mj.mj_forward(m, d)
        # Settle from 1 mm above contact. The upright control starts supported by its servos.
        settled = 0
        expected = DOWN.get(pose, [0, 0, -1])
        min_alignment = np.cos(np.deg2rad(10 if pose == "upright" else 30))
        for _ in range(2 * self.hz):
            self.advance(self.home, enable=pose == "upright")
            valid = np.dot(self.gravity(), expected) >= min_alignment and self.still()
            settled = settled + 1 if valid else 0
        self.assessed = settled - 1 >= .2 * self.hz
        self.filtered = self.position()
        self.bam.actuator.q_target_smooth = self.filtered.copy()
        self.queue = deque([self.filtered] * self.queue.maxlen, maxlen=self.queue.maxlen)
        self.anchor = self.filtered.copy()
        self.policy_ticks = 0
        self.tracking_ticks = np.zeros(len(self.legs), dtype=int)
        self.paced = np.zeros(len(self.legs), dtype=bool)
        self.paced_frames = 0
        self.catch_up_start = np.full(len(self.legs), -1)
        self.tracking_history = deque(maxlen=round(.1 * self.hz))
        self.tracking_longest = 0.
        self.first_tracking_fault = None
        self.phase = "confirming" if pose == "upright" else "recovering"
        self.since_tick = None
        self.eligible_s = self.failed_s = None

    def still(self):
        return np.linalg.norm(self.d.qvel[3:6]) <= .5 and np.max(abs(self.velocity())) <= .5

    def observe_readiness(self):
        # Replay the measurable active-balance predicates independently of true foot loads.
        # Times are relative to the first simulated policy write, after 200 ms assessing.
        upright = self.gravity()[2] <= -np.cos(np.deg2rad(10))
        still = self.still()
        supported = np.max(abs(self.position()[self.legs] - self.home[self.legs])) <= .35
        if self.phase == "failed":
            return
        lost_confirmation = self.phase == "confirming" and not upright
        lost_stance = self.phase == "eligible" and not (upright and still and supported)
        timed_out = self.phase != "eligible" and self.policy_ticks / self.hz + .2 > 15
        if lost_confirmation or lost_stance or timed_out:
            self.phase = "failed"
            self.failed_s = self.policy_ticks / self.hz
            return
        if self.phase == "eligible":
            return
        if self.phase == "recovering":
            condition = upright and still
            duration, next_phase = .2, "confirming"
        else:
            # The sample follows the write at (ticks - 1) / hz. That write must
            # have completed the activation ramp before the 500 ms can begin.
            condition = still and supported and self.policy_ticks - 1 >= 2 * self.hz
            duration, next_phase = .5, "eligible"
        if not condition:
            self.since_tick = None
        elif self.since_tick is None:
            self.since_tick = self.policy_ticks
        elif self.policy_ticks - self.since_tick >= round(duration * self.hz):
            self.phase, self.since_tick = next_phase, None
            if self.phase == "eligible":
                self.eligible_s = self.policy_ticks / self.hz

    def infer(self, vx):
        obs = np.r_[self.d.qvel[3:6], self.gravity(), self.position()-self.home,
                    self.velocity(), self.last_action, vx, np.zeros(12)].astype(np.float32)
        return self.session.run(["actions"], {"obs": obs[None, :]})[0][0]

    def policy_step(self, vx=0., driving=False):
        self.last_action = self.infer(vx)
        target = self.home + self.scale * self.last_action
        self.filtered += self.alpha * (target - self.filtered)
        blend = min(1., self.policy_ticks / (2 * self.hz))
        request = self.anchor + blend * (self.filtered - self.anchor)
        if self.phase == "recovering" and not driving and self.paced.any():
            previous = self.last_issued[self.legs]
            error = previous - self.position()[self.legs]
            advance = request[self.legs] - previous
            room = np.where(abs(error) > .35, 0., .35 + np.deg2rad(2) - abs(error))
            self.paced &= (advance * error >= 0) & (abs(advance) > room)
            request[self.legs] = np.where(self.paced, previous + np.sign(advance) * room,
                                          request[self.legs])
            self.paced_frames += int(self.paced.any())
        issued = self.advance(request, True)
        self.policy_ticks += 1
        if not driving:
            self.observe_readiness()
        self.check_tracking(issued, rising=self.phase == "recovering" and not driving)
        return issued

    def check_tracking(self, issued, rising):
        # This measurement follows advance(), so 'issued' is its preceding bus write.
        q = self.position()[self.legs]
        error = issued[self.legs] - q
        outside = abs(error) > .35
        margin = np.deg2rad(2)
        progressing = np.zeros_like(outside)
        if not rising:
            self.catch_up_start.fill(-1)
            self.paced.fill(False)
            self.tracking_history.clear()
        if rising and len(self.tracking_history) == self.tracking_history.maxlen:
            old_q, old_error = self.tracking_history[0]
            progressing = ((np.sign(old_error) == np.sign(error))
                           & ((q - old_q) * np.sign(error) >= margin)
                           & (abs(old_error) - abs(error) >= margin))
            settled = np.all([abs(e) <= .35 for _, e in self.tracking_history], axis=0)
            self.catch_up_start[~outside & ((.35 - abs(error) >= margin) | settled)] = -1
        self.tracking_ticks = np.where(outside, self.tracking_ticks + 1, 0)
        elapsed = np.maximum(0, self.tracking_ticks - 1) / self.hz
        self.tracking_longest = max(self.tracking_longest, float(elapsed.max()))
        elapsed = np.where(self.catch_up_start >= 0,
                           (self.policy_ticks - self.catch_up_start) / self.hz, elapsed)
        if rising and self.pace_ground_targets:
            self.paced |= outside & (elapsed >= .2)
        overdue = outside & (elapsed >= .3)
        grace = overdue & progressing & (elapsed < .6)
        new_grace = grace & (self.catch_up_start < 0)
        self.catch_up_start[new_grace] = self.policy_ticks - self.tracking_ticks[new_grace] + 1
        blocked = np.flatnonzero(overdue & ~grace)
        if blocked.size and self.first_tracking_fault is None:
            j = blocked[0]
            self.first_tracking_fault = {"joint": self.names[self.legs[j]],
                                         "at_s": self.policy_ticks/self.hz,
                                         "error_rad": round(float(abs(error[j])), 3)}
        if rising:
            self.tracking_history.append((q, error))

    def handoff(self, requested_vx):
        # From this same state, issue the zero handoff frame. Only the following frame
        # may accept fresh input. Retain the actor's history and target filters throughout.
        previous = self.policy_step(driving=True)
        start_xy = self.d.xpos[self.trunk, :2].copy()
        heading = self.d.xmat[self.trunk].reshape(3, 3)[:2, 0].copy()
        heading /= np.linalg.norm(heading)
        # Same sensor sample and filter history, but with zero velocity, for a paired
        # comparison isolating just the change due to the first fresh velocity command.
        zero_target = self.home + self.scale * self.infer(0.)
        zero_issued = self.encode(self.filtered + self.alpha * (zero_target - self.filtered))
        vx, command = 0., min(requested_vx, self.max_forward)
        peak_tilt, tilted_ticks = 0., 0
        result = {"requested_vx_m_s": requested_vx, "bounded_vx_m_s": command, "result": "completed"}
        for i in range(3 * self.hz):
            # robotd smooth_trial_twist, default cmd_alpha=0.2. New input refreshed at 50 Hz.
            vx += .2 * (command - vx)
            issued = self.policy_step(vx, driving=True)
            if i == 0:
                result.update(first_vx_m_s=round(vx, 4),
                              first_target_delta_rad=round(float(np.max(abs(issued - previous))), 5),
                              first_vs_zero_delta_rad=round(float(np.max(abs(issued - zero_issued))), 5))
            tilt = np.rad2deg(np.arccos(np.clip(-self.gravity()[2], -1., 1.)))
            peak_tilt = max(peak_tilt, float(tilt))
            tilted_ticks = tilted_ticks + 1 if self.gravity()[2] > -.5 else 0
            if self.first_tracking_fault:
                result.update(result="tracking_fault", fault=self.first_tracking_fault)
                break
            if (tilted_ticks - 1) / self.hz >= .2:
                result["result"] = "fall"
                break
        delta = self.d.xpos[self.trunk, :2] - start_xy
        result.update(elapsed_s=(i+1)/self.hz, max_tilt_deg=round(peak_tilt, 2),
                      forward_m=round(float(delta @ heading), 3),
                      left_m=round(float(delta @ [-heading[1], heading[0]]), 3))
        return result

    def stable(self):
        if self.gravity()[2] > -np.cos(np.deg2rad(10)) or not self.still():
            return False
        # Simulation-only ground truth: each ordinary sole must carry load without other support.
        loads = dict.fromkeys(self.feet, 0.)
        for i, contact in enumerate(self.d.contact):
            if self.floor not in contact.geom:
                continue
            other = int(contact.geom[1] if contact.geom[0] == self.floor else contact.geom[0])
            wrench = np.zeros(6)
            mj.mj_contactForce(self.m, self.d, i, wrench)
            if other not in loads and wrench[0] > .1:
                return False
            if other in loads:
                loads[other] += wrench[0]
        return min(loads.values()) > .1

    def prepare_home(self):
        """Test a fixed preparation pose on the ground before starting the actor."""
        start = self.position().copy()
        ticks = int(np.ceil(max(2., np.max(abs(self.home - start))) * self.hz))
        settled = 0
        tracking = np.zeros(len(self.legs), dtype=int)
        for tick in range(1, ticks + 2 * self.hz + 1):
            issued = self.advance(start + min(1., tick / ticks) * (self.home - start), True)
            error = abs(issued - self.position())
            tracking = np.where(error[self.legs] > .35, tracking + 1, 0)
            blocked = np.flatnonzero((tracking - 1) / self.hz >= .3)
            if blocked.size:
                return {"result": "preparation_tracking_fault", "at_s": tick / self.hz,
                        "joint": self.names[self.legs[blocked[0]]]}
            at_home = (tick >= ticks and np.max(abs(self.position() - self.home)) <= np.deg2rad(5)
                       and self.still())
            settled = settled + 1 if at_home else 0
            if settled >= 3:
                # Preserve contacts, velocity, motor backlash, and the delayed commands.
                self.anchor = issued
                self.filtered = self.position().copy()
                return {"result": "ready", "at_s": tick / self.hz,
                        "gravity": self.gravity().round(3).tolist()}
        residual = np.rad2deg(abs(self.position() - self.home))
        worst = int(np.argmax(residual))
        return {"result": "preparation_home_not_reached", "at_s": tick / self.hz,
                "joint": self.names[worst], "error_deg": round(float(residual[worst]), 2),
                "still": bool(self.still())}

    def run(self, pose, diagnostic, handoff, prepare_home=False):
        self.reset(pose)
        g = self.gravity()
        result = {"start_gravity": g.round(3).tolist(), "time_to_stand_s": None,
                  "home_hold": None, "result": "no_stable_stand"}
        if not self.assessed:
            result["result"] = "start_did_not_settle_as_requested"
            return result
        if prepare_home and pose in DOWN:
            result["preparation"] = self.prepare_home()
            if result["preparation"]["result"] != "ready":
                result["result"] = result["preparation"]["result"]
                return result
        stable_ticks = 0
        for tick in range(15 * self.hz):
            self.policy_step()
            if self.first_tracking_fault and not diagnostic:
                break
            stable_ticks = stable_ticks + 1 if self.stable() else 0
            if stable_ticks >= self.hz:
                result["time_to_stand_s"] = (tick+1)/self.hz
                break
        result["max_tracking_divergence_s"] = self.tracking_longest
        result["first_tracking_fault"] = self.first_tracking_fault
        result["recovery_clipped_frames"] = self.clip_frames
        result["recovery_paced_frames"] = self.paced_frames
        result.update(readiness_at_s=self.eligible_s, readiness_failure_at_s=self.failed_s)
        if self.first_tracking_fault and not diagnostic:
            result["result"] = "tracking_fault"
            return result
        if result["time_to_stand_s"] is None:
            return result
        active_ok = True
        active_home_ticks = 0
        for _ in range(3 * self.hz):
            self.policy_step()
            result.update(readiness_at_s=self.eligible_s, readiness_failure_at_s=self.failed_s)
            if self.first_tracking_fault and not diagnostic:
                result.update(result="standby_tracking_fault", first_tracking_fault=self.first_tracking_fault)
                return result
            stable = self.stable() and np.max(abs(self.position()[self.legs]-self.home[self.legs])) <= .35
            active_ok = active_ok and stable
            active_home_ticks += int(stable and np.max(abs(self.position()-self.home)) <= np.deg2rad(5))
        result["active_standby"] = bool(active_ok)
        result["active_home_frames"] = active_home_ticks
        if handoff is not None:
            result["result"] = "physical_stand_observed"
            if active_ok and self.phase == "eligible" and not self.first_tracking_fault:
                result["handoff"] = self.handoff(handoff)
            return result
        anchor = self.position()
        duration = max(2., np.max(abs(anchor-self.home)))  # at most 1 rad/s toward HOME
        steps = int(np.ceil(duration*self.hz))
        for i in range(steps):
            self.advance(anchor + (i+1)/steps*(self.home-anchor), True)
        held = stable_posture = True
        max_error = 0.
        for _ in range(3 * self.hz):
            self.advance(self.home, True)
            error = np.max(abs(self.position()-self.home))
            stable_posture = self.stable() and stable_posture
            max_error = max(max_error, error)
            held = stable_posture and error <= np.deg2rad(5) and held
        result["home_stable_on_feet"] = bool(stable_posture)
        result["home_max_error_deg"] = round(float(np.rad2deg(max_error)), 2)
        result.update(home_hold=bool(held), result="physical_stand_observed")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path, help="training robot_allcollisions_backlash.xml")
    parser.add_argument("--trials", type=int, default=3, help="distinct seeds per posture")
    parser.add_argument("--baseline-tracking", action="store_true",
                        help="replay the previous tracking guard without pacing outgoing goals")
    parser.add_argument("--prepare-home", action="store_true",
                        help="test moving to joint HOME on the ground before starting velstand")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diagnostic", action="store_true",
                        help="continue simulated motion after a tracking fault; never counts as a passing recovery")
    mode.add_argument("--handoff", nargs="?", type=float, const=.1, metavar="VX",
                      help="after confirmed standby, apply fresh forward input (default 0.1 m/s) instead of HOME")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    if args.handoff is not None and (not np.isfinite(args.handoff) or args.handoff <= 0):
        parser.error("--handoff requires a positive finite forward speed")
    xml_digest = hashlib.sha256(args.xml.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if xml_digest != XML_SHA256_LF:
        parser.error("expected the HD1910 training XML from microduck_rl at 8d0db749")
    folder = ROOT / "models/walk"
    contract = json.loads((folder / "deployment-contract.json").read_bytes())
    execution = json.loads((folder / "deployment-execution.json").read_bytes())
    profile = json.loads((ROOT / "profiles/hd1910-walk-v2.json").read_bytes())
    weights = folder / "policy.onnx"
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if (profile["model_sha256"] != digest or execution["model_sha256"] != digest or
            any(profile[k] != execution[k] for k in ("action_scale", "head_lowpass", "legs_lowpass")) or
            profile["joint_order"] != contract["runtime_joint_order"] or
            profile["home_rad"] != contract["runtime_home_rad"]):
        raise ValueError("HD1910 weight, execution sidecar and profile do not agree")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(weights), options, providers=["CPUExecutionProvider"])
    results = {pose: [Trial(args.xml, contract, profile, session, seed,
                            pace_ground_targets=not args.baseline_tracking).run(
                          pose, args.diagnostic, args.handoff, args.prepare_home)
                      for seed in range(args.trials)] for pose in ["upright", *DOWN]}
    print(json.dumps({"policy_sha256": digest, "xml_sha256_lf": xml_digest,
                      "control_hz": profile["control_hz"], "tracking_guard": not args.diagnostic,
                      "pace_ground_targets": not args.baseline_tracking,
                      "ground_preparation": "home" if args.prepare_home else "none",
                      "handoff_vx_m_s": args.handoff,
                      "seeds": list(range(args.trials)),
                      "mujoco": mj.__version__, "onnxruntime": ort.__version__, "poses": results}, indent=2))


if __name__ == "__main__":
    main()
