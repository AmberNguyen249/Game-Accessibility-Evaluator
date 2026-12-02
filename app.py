from os import SEEK_END, sep
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import BadRequest, InternalServerError, RequestEntityTooLarge
from werkzeug.utils import secure_filename

from expert_system import InferenceEngine, QUESTIONNAIRE_FACTS
from visual_accessibility.integration import analyze_media

app = Flask(__name__)

MIB = 1024 * 1024
UPLOAD_LIMITS = {
    "image": ({".png", ".jpg", ".jpeg", ".webp"}, 10),
    "video": ({".mp4", ".avi", ".mov", ".webm"}, 100),
    "audio": ({".wav"}, 25),
    "text_file": ({".txt", ".srt", ".vtt"}, 2),
}
app.config["MAX_CONTENT_LENGTH"] = (
    sum(limit for _, limit in UPLOAD_LIMITS.values()) + 2
) * MIB


@app.get("/")
def index():
    return render_template("index.html")


@app.errorhandler(BadRequest)
def bad_request(error):
    return jsonify(error=error.description), 400


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(error):
    return jsonify(error=error.description), 413


@app.errorhandler(InternalServerError)
def internal_error(error):
    return jsonify(error="The evaluation could not be completed."), 500


@app.post("/evaluate")
def evaluate():
    if request.mimetype != "multipart/form-data" or not request.mimetype_params.get("boundary"):
        return jsonify(error="Submit the evaluation as multipart form data."), 400

    game_name = request.form.get("game_name", "").strip()
    if not game_name:
        return jsonify(error="Please enter a game name."), 400

    validated_uploads = {}
    for field, uploads in request.files.lists():
        if field not in UPLOAD_LIMITS:
            return jsonify(error=f"Unexpected upload field: {field}."), 400
        if len(uploads) != 1:
            return jsonify(error=f"Upload at most one file for {field}."), 400

        upload = uploads[0]
        extensions, limit = UPLOAD_LIMITS[field]
        size = upload.stream.seek(0, SEEK_END)
        upload.stream.seek(0)
        if not upload.filename and size == 0:
            continue  # Browsers include unused file inputs as empty parts.
        if Path(upload.filename or "").suffix.lower() not in extensions:
            allowed = ", ".join(sorted(extensions))
            return jsonify(error=f"Unsupported file type for {field}. Use {allowed}."), 400
        if size == 0:
            return jsonify(error=f"The file for {field} is empty."), 400
        if size > limit * MIB:
            return jsonify(error=f"The file for {field} exceeds the {limit} MB limit."), 413
        validated_uploads[field] = upload

    answers = {field: request.form.get(field, "unknown") for field in QUESTIONNAIRE_FACTS}
    pending_warnings = [
        f"Automatic analysis is unavailable for the uploaded {label} file."
        for field, label in (("audio", "audio"), ("text_file", "text"))
        if field in validated_uploads
    ]
    module_outputs = [{"warnings": pending_warnings}] if pending_warnings else []
    with TemporaryDirectory(prefix="game-accessibility-") as directory:
        workspace = Path(directory).resolve()
        media_paths = {"image": [], "video": []}
        for field, paths in media_paths.items():
            if field not in validated_uploads:
                continue
            upload = validated_uploads[field]
            original = Path(upload.filename)
            stem = secure_filename(original.stem)[:120] or field
            destination = workspace / field / f"{stem}{original.suffix.lower()}"
            destination.parent.mkdir()
            upload.save(destination)
            paths.append(destination)

        if media_paths["image"] or media_paths["video"]:
            visual = analyze_media(
                image_paths=media_paths["image"],
                video_paths=media_paths["video"],
                output_dir=workspace / "results",
            )
            visual["warnings"] = [
                warning.replace(f"{workspace}{sep}", "") for warning in visual["warnings"]
            ]
            module_outputs.append(visual)

        # The engine exposes evidence summaries and selected measurements.
        # Raw visual results contain private paths and stay within this request.
        result = InferenceEngine().evaluate(answers, module_outputs)

    return jsonify(game_name=game_name, **result)


if __name__ == "__main__":
    app.run()
