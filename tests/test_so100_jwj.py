"""Offline routing tests. No serial ports, cameras, downloads or GPU required."""
import os
import unittest
from dataclasses import dataclass
from unittest.mock import patch

import draccus
import numpy as np
import torch

from lerobot.common.robot_devices.robots.configs import RobotConfig
from lerobot.common.robot_devices.robots.manipulator import ManipulatorRobot
from lerobot.common.robot_devices.robots.utils import make_robot_config


@dataclass
class Options:
    robot: RobotConfig


class Bus:
    def __init__(self, config, value):
        self.motors = config.motors
        self.motor_names = list(self.motors)
        self.pos = np.arange(6, dtype=np.int32) + value
        self.goal = None

    def read(self, register):
        assert register == "Present_Position"
        return self.pos.copy()

    def write(self, register, value):
        assert register == "Goal_Position"
        self.goal = value.copy()

    def disconnect(self):
        pass


class View:
    def __init__(self, value):
        self.value = value
        self.logs = {"delta_timestamp_s": 0}

    def async_read(self):
        return np.full((480, 640, 3), self.value, dtype=np.uint8)

    def disconnect(self):
        pass


class TestBimanual(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_cli_and_factory(self):
        cfg = draccus.parse(Options, args=["--robot.type=so100_jwj"]).robot
        self.assertEqual(cfg, make_robot_config("so100_jwj"))
        self.assertEqual(list(make_robot_config("so100").leader_arms), ["main"])
        self.assertEqual(cfg.type, "so100_jwj")
        self.assertEqual(list(cfg.cameras), ["D435i", "D455"])
        self.assertTrue(all((c.width, c.height, c.fps, c.use_depth) == (640, 480, 30, False)
                            for c in cfg.cameras.values()))
        with self.assertRaises(ValueError):
            cfg.validate_cameras()
        with patch.dict(os.environ, SO100_D435I_SERIAL="123", SO100_D455_SERIAL="456"):
            make_robot_config("so100_jwj").validate_cameras()
        with patch.dict(os.environ, SO100_LEFT_LEADER="/dev/ttyACM1"):
            with self.assertRaises(ValueError):
                make_robot_config("so100_jwj")

    @patch.dict(os.environ, {}, clear=True)
    def test_control_and_feature_order(self):
        cfg = make_robot_config("so100_jwj")
        robot = ManipulatorRobot.__new__(ManipulatorRobot)
        robot.config, robot.logs = cfg, {}
        robot.leader_arms = {k: Bus(v, 10 * i) for i, (k, v) in enumerate(cfg.leader_arms.items())}
        robot.follower_arms = {k: Bus(v, 20 + 10 * i) for i, (k, v) in enumerate(cfg.follower_arms.items())}
        robot.cameras = {"D435i": View(1), "D455": View(2)}
        robot.is_connected = True
        self.addCleanup(robot.disconnect)
        obs, act = robot.teleop_step(record_data=True)
        self.assertEqual(act["action"].tolist(), [*range(6), *range(10, 16)])
        self.assertEqual(obs["observation.state"].tolist(), [*range(20, 26), *range(30, 36)])
        self.assertEqual(robot.motor_features["action"]["names"][5:7], ["left_gripper", "right_shoulder_pan"])
        for n, side in enumerate(("left", "right")):
            np.testing.assert_array_equal(robot.follower_arms[side].goal, robot.leader_arms[side].pos)
        for n, name in enumerate(("D435i", "D455"), 1):
            image = obs["observation.images." + name]
            self.assertEqual(tuple(image.shape), (480, 640, 3))
            self.assertEqual(image[0, 0, 0].item(), n)
        robot.send_action(torch.arange(12))
        for n, side in enumerate(("left", "right")):
            np.testing.assert_array_equal(robot.follower_arms[side].goal, np.arange(6) + 6 * n)


if __name__ == "__main__":
    unittest.main()
