"""Generate a fictional game HUD used solely for testing the visual analyzer."""
from pathlib import Path
import cv2
import numpy as np

out = Path(__file__).with_name("sample_game_ui.png")
canvas = np.zeros((540, 960, 3), dtype=np.uint8)
canvas[:] = (50, 38, 26)  # BGR dark blue backdrop
# Background environment is deliberately abstract.
cv2.rectangle(canvas, (500, 75), (900, 480), (88, 72, 46), -1)
cv2.circle(canvas, (700, 265), 110, (105, 119, 79), -1)
cv2.rectangle(canvas, (680, 340), (725, 510), (68, 86, 65), -1)
# HUD panel with two text labels and different contrast levels.
panel_bgr = (54, 43, 35)
cv2.rectangle(canvas, (32, 36), (486, 263), panel_bgr, -1)
cv2.rectangle(canvas, (32, 36), (486, 263), (113, 101, 86), 2)
text_color_1 = (245, 245, 245)
text_color_2 = (110, 98, 92)  # Low contrast against the panel
cv2.putText(canvas, "HEALTH 100", (65, 104), cv2.FONT_HERSHEY_SIMPLEX, 0.93, text_color_1, 2, cv2.LINE_8)
cv2.putText(canvas, "QUEST OBJECTIVE", (65, 191), cv2.FONT_HERSHEY_SIMPLEX, 0.83, text_color_2, 2, cv2.LINE_8)
cv2.putText(canvas, "SAMPLE GAME HUD", (66, 242), cv2.FONT_HERSHEY_SIMPLEX, 0.49, (190, 178, 162), 1, cv2.LINE_8)
cv2.imwrite(str(out), canvas)

# Find an actual non-anti-aliased foreground pixel for each line.
def find_text_pixel(color, bounds):
    x1, y1, x2, y2 = bounds
    roi = canvas[y1:y2, x1:x2]
    matches = np.argwhere(np.all(roi == color, axis=2))
    if not len(matches):
        raise RuntimeError(f"No pixel for color {color}")
    row, col = matches[len(matches) // 2]
    return [int(col + x1), int(row + y1)]

point1 = find_text_pixel(text_color_1, (65, 75, 400, 115))
point2 = find_text_pixel(text_color_2, (65, 160, 440, 201))
print("High contrast pixel:", point1)
print("Low contrast pixel:", point2)
print("Background pixel [40, 150] ->", canvas[150, 40].tolist())
print("Demo image:", out)
