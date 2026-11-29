"""Click foreground/background pixels to obtain coordinates and RGB values.

Usage: python tools/pick_points.py path/to/screenshot.png
Requires a desktop environment (OpenCV's built-in display window).
"""
from __future__ import annotations
import argparse
import cv2
import numpy as np

parser = argparse.ArgumentParser(description="Click pixels and copy their [x, y] points into demo_config.json")
parser.add_argument("image", help="Path to screenshot")
args = parser.parse_args()
image = cv2.imdecode(np.fromfile(args.image, dtype=np.uint8), cv2.IMREAD_COLOR)
if image is None:
    raise SystemExit("Could not open image")
window = "Click pixels (q to quit)"

def click(event, x, y, flags, userdata):
    if event == cv2.EVENT_LBUTTONDOWN:
        b, g, r = [int(v) for v in image[y, x]]
        print(f"point: [{x}, {y}]    RGB: [{r}, {g}, {b}]")

cv2.namedWindow(window, cv2.WINDOW_NORMAL)
cv2.setMouseCallback(window, click)
cv2.imshow(window, image)
print("Left-click inside text, then on nearby background. Press q or Esc to close.")
while True:
    key = cv2.waitKey(50) & 0xFF
    if key in (ord("q"), 27):
        break
    if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
        break
cv2.destroyAllWindows()
