import argparse
import time
from pathlib import Path

import cv2
import serial

from smartsignal.config import MEDIAN_X
from smartsignal.detector import VehicleDetector
from smartsignal.pipeline import analyze

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

ALL_RED_SECONDS = 1
YELLOW_SECONDS = 3
PRE_ANALYSE_SECONDS = 15


class DirectionImages:
    """Gets saved traffic images in order from each direction folder."""

    def __init__(self, root):
        self.images = {}
        self.indices = {direction: 0 for direction in range(1, 5)}

        for direction in range(1, 5):
            folder = root / f"direction_{direction}"
            files = []

            if folder.exists():
                files = sorted(
                    path
                    for path in folder.iterdir()
                    if path.suffix.lower() in IMAGE_EXTENSIONS
                )

            if not files:
                raise FileNotFoundError(
                    f"Put at least one image inside: {folder}"
                )

            self.images[direction] = files

    def next(self, direction):
        files = self.images[direction]
        index = self.indices[direction]
        self.indices[direction] = (index + 1) % len(files)
        return files[index]


def drain_serial(board):
    """Read and print all pending lines from Arduino."""
    last_line = ""
    while board.in_waiting > 0:
        line = board.readline().decode("ascii", errors="replace").strip()
        if line:
            print(f"Arduino: {line}")
            last_line = line
    return last_line


def send(board, command):
    """Flush stale output, send a command, and wait for acknowledgement."""
    drain_serial(board)
    board.write((command + "\n").encode("ascii"))
    board.flush()

    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        reply = drain_serial(board)
        if reply:
            return reply
        time.sleep(0.02)

    return ""


def analyse_direction(direction, image_source, detector, median_x, preview):
    """Run YOLO on one saved image and return calculated green time."""
    image_path = image_source.next(direction)
    frame = cv2.imread(str(image_path))

    if frame is None:
        raise RuntimeError(f"Could not open image: {image_path}")

    result = analyze(frame, detector, median_x)
    green_time = result["green_time_s"]

    print(
        f"Direction {direction}: {image_path.name} -> "
        f"green for {green_time} seconds"
    )

    if preview:
        output = frame.copy()
        cv2.putText(
            output,
            f"Direction {direction}: green {green_time}s",
            (30, 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 255, 255),
            2,
        )
        cv2.imshow("SmartSignal Preview", output)
        cv2.waitKey(1)

    return green_time


def wait_until(target_time, board=None):
    """Wait until target_time while printing live Arduino status updates."""
    while True:
        if board is not None:
            drain_serial(board)

        remaining = target_time - time.monotonic()
        if remaining <= 0:
            return

        time.sleep(min(remaining, 0.1))


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--port",
        required=True,
        help="Arduino serial port, for example /dev/ttyACM0",
    )

    parser.add_argument(
        "--images-root",
        type=Path,
        default=Path("samples"),
        help="Folder containing direction_1 to direction_4",
    )

    parser.add_argument(
        "--cycles",
        type=int,
        default=1,
        help="Number of full rotations. Default: 1",
    )

    parser.add_argument(
        "--median-x",
        type=int,
        default=MEDIAN_X,
    )

    parser.add_argument(
        "--preview",
        action="store_true",
    )

    args = parser.parse_args()

    if args.cycles < 1:
        raise ValueError("--cycles must be at least 1")

    image_source = DirectionImages(args.images_root)
    detector = VehicleDetector()

    board = serial.Serial(args.port, 9600, timeout=0.2)
    time.sleep(2.0)
    board.reset_input_buffer()

    directions = [1, 2, 3, 4] * args.cycles
    prepared = {}

    try:
        # Analyse Direction 1 before the demo starts.
        prepared[directions[0]] = analyse_direction(
            directions[0],
            image_source,
            detector,
            args.median_x,
            args.preview,
        )

        for index, direction in enumerate(directions):
            green_time = prepared.pop(direction)

            print(
                f"Starting Direction {direction} "
                f"for {green_time} seconds."
            )

            send(board, f"CYCLE {direction} {green_time}")
            cycle_started = time.monotonic()

            if index + 1 < len(directions):
                next_direction = directions[index + 1]

                # Detect the next direction 15 seconds before
                # it receives its green signal.
                analyse_at = cycle_started + ALL_RED_SECONDS + max(
                    0,
                    green_time
                    - (
                        PRE_ANALYSE_SECONDS
                        - YELLOW_SECONDS
                        - ALL_RED_SECONDS
                    ),
                )

                wait_until(analyse_at, board)

                prepared[next_direction] = analyse_direction(
                    next_direction,
                    image_source,
                    detector,
                    args.median_x,
                    args.preview,
                )

            # Arduino finishes after:
            # 1s all-red + green time + 3s yellow (+ 0.2s clock-drift margin).
            wait_until(
                cycle_started
                + ALL_RED_SECONDS
                + green_time
                + YELLOW_SECONDS
                + 0.2,
                board,
            )

    finally:
        if board.is_open:
            board.write(b"STOP\n")
            board.flush()
            time.sleep(0.1)
            drain_serial(board)
            board.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()