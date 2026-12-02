
# Game Accessibility Evaluator

**University of Florida — CIS4930: Multimedia Expert Systems**  
Fall 2026

## Project Overview

The Game Accessibility Evaluator is a multimedia expert system designed to identify accessibility barriers in video games and provide recommendations for improvement. The system combines multimedia processing, expert-defined accessibility rules, and forward-chaining inference to evaluate screenshots, gameplay videos, audio recordings, text, and control configurations.

Our goal is to help game developers identify accessibility concerns and create more inclusive gaming experiences for players with different accessibility needs.

## Team Members

Name & Role 
Amber Nguyen: Project Manager and Frontend Developer 
Isaac Zeng: Visual Processing Developer 
Caleb Schutz: Audio and Controls Developer 
Anthony Johnson: Knowledge Base and Inference Developer 
Connor Patchen: Backend and Testing Developer 

## Features

- Interactive and responsive user interface
- Screenshot, gameplay video, audio, and text uploads
- Multimedia previews and file validation
- Accessibility questionnaire containing ten expert-defined rules
- Image, video, and audio analysis
- Control accessibility evaluation
- Forward-chaining inference engine
- Accessibility findings and severity classifications
- Personalized accessibility recommendations
- Expert review and feedback
- Downloadable evaluation reports
- Printable PDF results

## Accessibility Rules

Rule & Accessibility Issue 
| R1 | Insufficient text contrast |
| R2 | Difficult-to-read interface text |
| R3 | Missing captions or subtitles |
| R4 | Potentially excessive flashing effects |
| R5 | Non-customizable controls |
| R6 | Required rapid button presses |
| R7 | Non-adjustable time limits |
| R8 | Missing or unclear interface labels |
| R9 | Background audio interfering with important sounds |
| R10 | Instructions disappearing too quickly |

## Technologies Used

- Python
- Flask
- HTML
- CSS
- JavaScript
- OpenCV
- NumPy
- Pillow
- SciPy
- Pytest
- Git and GitHub

## Installation

### 1. Clone the repository

    git clone <repository-url>
    cd Game-Accessibility-Evaluator

### 2. Create a virtual environment

Windows:

    py -m venv .venv
    .\.venv\Scripts\Activate.ps1

macOS/Linux:

    python3 -m venv .venv
    source .venv/bin/activate

### 3. Install dependencies

    python -m pip install -r requirements.txt

## Running the Application

### Frontend Development Mode

    python -m http.server 8000

Open the following URL in your browser:

http://localhost:8000/templates/index.html

This mode allows users to test the interface, multimedia previews, and questionnaire without the Flask backend.

### Flask Application

To serve the interface and evaluate questionnaire answers, screenshots, gameplay videos, WAV audio, caption files, and control configurations, run:

    python app.py

Open the following URL:

http://127.0.0.1:5000

Install Tesseract OCR separately for screenshot text analysis. On Windows, set
`TESSERACT_CMD` to the executable path if it is unavailable on `PATH`. WAV and
text uploads now produce audio/caption measurements. Install FFmpeg separately
for optional audio extraction from gameplay videos. Use the existing questionnaire
or the optional JSON configuration for contextual audio and control checks.
See [Audio and Controls implementation](audio_controls/README.md) for the demo,
configuration format, tests, and limitations.

## How to Use

1. Enter the game name and select its platform.
2. Upload relevant screenshots, gameplay videos, audio recordings, or text files. Optionally enter the audio and control JSON configuration at the bottom of Step 2.
3. Complete the accessibility questionnaire.
4. Provide additional observations if necessary.
5. Select Evaluate Accessibility.
6. Review accessibility findings and recommendations.
7. Confirm or dismiss findings through the expert review interface.
8. Download or print the evaluation report.

## Supported File Formats

| Media Type | Formats |
| Images | PNG, JPG, JPEG, WEBP |
| Videos | MP4, AVI, MOV, WEBM |
| Audio | WAV |
| Text | TXT, SRT, VTT |

## Testing

The project uses functional testing, unit testing, and integration testing to evaluate system reliability and accessibility rule accuracy.

After installing `requirements.txt`, install pytest and run the suite:

    python -m pip install pytest
    python -m pytest -v

The Flask tests cover questionnaire-only submissions, screenshot and video
analysis, audio and controls, rejected uploads, and partial analysis failures.
To repeat the browser check, submit an evaluation with two findings, confirm one
and dismiss the other, and add a review note. Download the text report and check
that it includes both decisions and the note. Use Print to verify that the
results appear in the print preview and can be saved as a PDF.

## Project Status

Currently in development for Milestone #3: Implementation and Testing.

- [x] Project planning
- [x] System analysis and design
- [x] Accessibility rule definition
- [x] Development environment setup
- [x] Initial frontend implementation
- [ ] Multimedia processing verification
- [ ] Knowledge base and inference engine verification
- [x] Backend integration
- [x] System testing
- [ ] Final report
- [ ] Demonstration video

## Limitations

The system identifies potential accessibility barriers based on available multimedia inputs and expert-defined rules. Some accessibility conditions require human observation and expert judgment. The system is intended to assist accessibility evaluations and does not provide formal accessibility or photosensitivity safety certification.

## References

- [Game Accessibility Guidelines](https://gameaccessibilityguidelines.com/)
- [Web Content Accessibility Guidelines](https://www.w3.org/WAI/standards-guidelines/wcag/)
- [Flask Documentation](https://flask.palletsprojects.com/)
- [OpenCV Documentation](https://docs.opencv.org/)
- [Python Documentation](https://docs.python.org/3/)

