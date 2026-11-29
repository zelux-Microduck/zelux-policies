//! Offline harness: no RobotIo, UART, socket, torque or target writes.
mod control;
use duck_control::{Sensors, DEFAULT_POSITION};
use duck_control::obs::{Command, BodyPose};
use duck_control::policy::{Policy, PolicyPaths};
use control::{Controller, Tuning, SkillTuning};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let model = std::env::args_os().nth(1).ok_or("model path required")?;
    let policy = Policy::load(&PolicyPaths {walk: model.into(), ..Default::default()}, 0.05)?;
    let mut controller = Controller::new(policy, Tuning {action_scale: 1.0,
        head_lowpass: Some(0.5), legs_lowpass: Some(0.7), ..Default::default()},
        SkillTuning {skills: vec![], ..Default::default()});
    for tick in 0..4000 {
        if tick % 333 == 0 { controller.reset(); }
        let mut sensors = Sensors::default();
        sensors.positions = std::array::from_fn(|j| DEFAULT_POSITION[j] +
            (((tick * (j + 3)) % 31) as f64 - 15.0) * 0.0005);
        sensors.velocities = std::array::from_fn(|j| (((tick + j * 7) % 23) as f64 - 11.0) * 0.01);
        sensors.imu.gyro = [((tick % 7) as f64 - 3.0) * 0.003, 0.005, -0.007];
        sensors.imu.gravity = [0.01, -0.02, -0.9997499687421851];
        sensors.imu.quat = [1.0, 0.0, 0.0, 0.0];
        let command = Command {twist: match tick / 500 % 4 {
            0 => [0.0; 3], 1 => [0.02, 0.0, 0.0],
            2 => [-0.01, 0.01, 0.02], _ => [0.0, 0.0, -0.03]},
            head: [0.01, -0.01, 0.02, -0.005],
            body: BodyPose {z: 0.001, roll: 0.002, pitch: -0.003}};
        let step = controller.step(&sensors, &command, false, 0.02, 1.0)?;
        println!("{}", serde_json::json!({"tick": tick, "targets": step.targets,
            "action": controller.replay_raw_action(), "gain": step.gain}));
    }
    Ok(())
}
