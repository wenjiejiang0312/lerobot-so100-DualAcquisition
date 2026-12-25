"""Check a local SO-100 dual-view LeRobot v2.1 recording without uploading any data."""
import argparse
import json
from pathlib import Path

import av
import numpy as np
import pyarrow.parquet as pq

JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
NAMES = [f"{arm}_{joint}" for arm in ("left", "right") for joint in JOINTS]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify(root: Path, decode=False):
    info = json.loads((root / "meta/info.json").read_text(encoding="utf-8"))
    check(info["robot_type"] == "so100_jwj", "Unexpected robot type")
    episodes = (root / "meta/episodes.jsonl").read_text(encoding="utf-8").splitlines()
    check(len(episodes) == info["total_episodes"] > 0, "Episode count mismatch")
    for key in ("action", "observation.state"):
        check(info["features"][key]["names"] == NAMES, f"Unexpected channel order for {key}")
    total, videos, lengths = 0, 0, []
    for i, line in enumerate(episodes):
        ep = json.loads(line)
        n = ep["length"]
        check(ep["episode_index"] == i and n > 0, f"Invalid episode {i}")
        chunk = f"chunk-{i // info['chunks_size']:03d}"
        filename = f"episode_{i:06d}"
        table = pq.ParquetFile(root / "data" / chunk / (filename + ".parquet")).read()
        check(table.num_rows == n, f"Length mismatch at {i}")
        for column, expected in (("frame_index", np.arange(n)), ("episode_index", i),
                                 ("index", np.arange(total, total + n))):
            check(np.all(table[column].to_numpy() == expected), f"{column} mismatch at {i}")
        for key in ("action", "observation.state"):
            values = np.asarray(table[key].to_pylist(), dtype=np.float32)
            check(values.shape == (n, 12) and np.isfinite(values).all(), f"Invalid {key} at {i}")
        for cam in ("D435i", "D455"):
            path = root / "videos" / chunk / ("observation.images." + cam) / (filename + ".mp4")
            with av.open(str(path)) as video:
                stream = video.streams.video[0]
                check((stream.width, stream.height, stream.average_rate) == (640, 480, info["fps"]),
                      f"Unexpected stream format at {path}")
                check(stream.codec_context.name == "h264", f"Unexpected codec at {path}")
                frames = stream.frames
                if decode or not frames:
                    stream.thread_type = "AUTO"
                    frames = sum(1 for _ in video.decode(stream))
                check(frames == n, f"{path} has {frames} frames, expected {n}")
            videos += 1
        lengths.append(n)
        total += n
    check(total == info["total_frames"] and videos == info["total_videos"], "Totals mismatch")
    return dict(episodes=len(episodes), steps=total, videos=videos, fps=info["fps"],
                nominal_minutes=round(total / info["fps"] / 60, 2),
                shortest=min(lengths), longest=max(lengths), full_decode=decode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--decode", action="store_true", help="Decode every video frame")
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.decode), indent=2))
