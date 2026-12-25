"""Preview the two color streams independently of the four motor buses. Press q to close."""
import os
from contextlib import ExitStack

import cv2
import numpy as np
import pyrealsense2 as rs


def main():
    serials = {"D435i": os.getenv("SO100_D435I_SERIAL"), "D455": os.getenv("SO100_D455_SERIAL")}
    if not all(serials.values()) or len(set(serials.values())) != 2:
        raise ValueError("Set SO100_D435I_SERIAL and SO100_D455_SERIAL to different serial numbers.")
    with ExitStack() as stack:
        stack.callback(cv2.destroyAllWindows)
        streams = {}
        for name, serial in serials.items():
            pipeline, config = rs.pipeline(), rs.config()
            config.enable_device(serial)
            config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
            pipeline.start(config)
            stack.callback(pipeline.stop)
            streams[name] = pipeline
        while True:
            for name, pipeline in streams.items():
                frame = pipeline.wait_for_frames().get_color_frame()
                if frame:
                    cv2.imshow(name, np.asanyarray(frame.get_data()))
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break


if __name__ == "__main__":
    main()
