
// ==========================================
// ACCESSIBILITY QUESTIONNAIRE
// ==========================================

const questions = [
    {
        id: "low_contrast",
        rule: "R1",
        category: "Visual",
        text: "Is essential UI text contrast below 4.5:1?"
    },
    {
        id: "unreadable_text",
        rule: "R2",
        category: "Visual",
        text: "Is essential UI text difficult to read at the intended display size?"
    },
    {
        id: "missing_subtitles",
        rule: "R3",
        category: "Audio",
        text: "Is spoken dialogue missing captions or subtitles?"
    },
    {
        id: "excessive_flashing",
        rule: "R4",
        category: "Visual",
        text: "Are potentially excessive flashing effects present?"
    },
    {
        id: "fixed_controls",
        rule: "R5",
        category: "Controls",
        text: "Are players unable to customize essential control mappings?"
    },
    {
        id: "rapid_button_presses",
        rule: "R6",
        category: "Controls",
        text: "Do essential gameplay actions require repeated rapid button presses?"
    },
    {
        id: "fixed_time_limits",
        rule: "R7",
        category: "Gameplay",
        text: "Are timed gameplay tasks present without timing adjustments?"
    },
    {
        id: "unclear_labels",
        rule: "R8",
        category: "Visual",
        text: "Do important interface elements lack clear labels or recognizable symbols?"
    },
    {
        id: "audio_interference",
        rule: "R9",
        category: "Audio",
        text: "Does background audio interfere with dialogue or important sound cues?"
    },
    {
        id: "short_instruction_duration",
        rule: "R10",
        category: "Text",
        text: "Do essential instructions disappear before players can reasonably read them?"
    }
];

const form = document.getElementById("evaluation-form");
const questionContainer = document.getElementById("questions");
const evaluateButton = document.getElementById("evaluate-button");
const errorMessage = document.getElementById("error-message");
const loadingMessage = document.getElementById("loading-message");

let currentResult = null;
let expertReviews = {};
const previewUrls = {};


// ==========================================
// CREATE QUESTIONNAIRE
// ==========================================

function createQuestions() {

    questions.forEach(question => {

        const row = document.createElement("div");
        row.className = "question";

        const info = document.createElement("div");
        info.className = "question-info";

        const category = document.createElement("span");
        category.className = "question-category";

        category.textContent =
            `${question.rule} | ${question.category}`;

        const label = document.createElement("label");
        label.htmlFor = question.id;
        label.textContent = question.text;

        const select = document.createElement("select");

        select.id = question.id;
        select.name = question.id;

        ["unknown", "yes", "no"].forEach(value => {

            const option = document.createElement("option");

            option.value = value;

            option.textContent =
                value.charAt(0).toUpperCase() +
                value.slice(1);

            select.appendChild(option);
        });

        select.addEventListener("change", updateProgress);

        info.append(category, label);
        row.append(info, select);
        questionContainer.appendChild(row);
    });
}

function updateProgress() {

    const answered = questions.filter(question => {

        return document.getElementById(question.id).value
            !== "unknown";

    }).length;

    document.getElementById("question-count").textContent =
        `${answered} of 10 questions answered`;

    document.getElementById("question-progress").value =
        answered;
}

createQuestions();


// ==========================================
// MULTIMEDIA FILE VALIDATION
// ==========================================

const fileSettings = {
    image: {
        extensions: ["png", "jpg", "jpeg", "webp"],
        maxSize: 10 * 1024 * 1024
    },
    video: {
        extensions: ["mp4", "avi", "mov", "webm"],
        maxSize: 100 * 1024 * 1024
    },
    audio: {
        extensions: ["wav"],
        maxSize: 25 * 1024 * 1024
    },
    text: {
        extensions: ["txt", "srt", "vtt"],
        maxSize: 2 * 1024 * 1024
    }
};

function validateFile(file, type) {

    const settings = fileSettings[type];

    const extension =
        file.name.split(".").pop().toLowerCase();

    if (!settings.extensions.includes(extension)) {

        return "Unsupported file format.";
    }

    if (file.size === 0) {

        return "The selected file is empty.";
    }

    if (file.size > settings.maxSize) {

        const maxMB = settings.maxSize / (1024 * 1024);

        return `File exceeds the ${maxMB} MB limit.`;
    }

    return null;
}


// ==========================================
// MULTIMEDIA PREVIEWS
// ==========================================

function clearPreview(type) {

    const preview =
        document.getElementById(`${type}-preview`);

    if (previewUrls[type]) {

        URL.revokeObjectURL(previewUrls[type]);
        delete previewUrls[type];
    }

    if (type === "text") {

        preview.textContent = "";

    } else {

        if (type === "audio" || type === "video") {
            preview.pause();
        }

        preview.removeAttribute("src");

        if (type === "audio" || type === "video") {
            preview.load();
        }
    }

    preview.hidden = true;
}

function setupFilePreview(type) {

    const input =
        document.getElementById(`${type}-file`);

    const preview =
        document.getElementById(`${type}-preview`);

    const status =
        document.getElementById(`${type}-status`);

    input.addEventListener("change", async () => {

        clearPreview(type);

        const file = input.files[0];

        status.className = "file-status";

        if (!file) {

            status.textContent = "No file selected";
            return;
        }

        const validationError = validateFile(file, type);

        if (validationError) {

            status.textContent = validationError;
            status.classList.add("invalid");

            input.value = "";
            return;
        }

        const sizeMB = (file.size / 1024 / 1024).toFixed(2);

        status.textContent =
            `${file.name} (${sizeMB} MB)`;

        status.classList.add("valid");

        if (type === "text") {

            try {

                const content = await file.text();

                if (input.files[0] !== file) return;

                preview.textContent = content.slice(0, 3000);
                preview.hidden = false;

            } catch {

                status.textContent = "Unable to preview text file.";
                status.classList.add("invalid");
            }

        } else {

            const url = URL.createObjectURL(file);

            previewUrls[type] = url;

            preview.src = url;
            preview.hidden = false;

            preview.onerror = () => {

                status.textContent =
                    `${file.name}: Browser preview unavailable.`;

                preview.hidden = true;
            };
        }
    });
}

["image", "video", "audio", "text"].forEach(setupFilePreview);


// ==========================================
// SUBMIT EVALUATION TO FLASK
// ==========================================

form.addEventListener("submit", async event => {

    event.preventDefault();

    errorMessage.textContent = "";

    const gameName =
        document.getElementById("game-name").value.trim();

    if (!gameName) {

        errorMessage.textContent =
            "Please enter a game name.";

        return;
    }

    // FormData supports both text fields and file uploads.

    const formData = new FormData(form);

    formData.set("game_name", gameName);

    evaluateButton.disabled = true;
    evaluateButton.textContent = "Evaluating...";
    loadingMessage.hidden = false;

    document.getElementById("results").hidden = true;

    currentResult = null;
    expertReviews = {};

    try {

        const response = await fetch("/evaluate", {
            method: "POST",
            body: formData
        });

        let result;

        try {

            result = await response.json();

        } catch {

            throw new Error(
                `Backend returned an invalid response (${response.status}).`
            );
        }

        if (!response.ok) {

            throw new Error(
                result.error || "Evaluation failed."
            );
        }

        if (!Array.isArray(result.findings)) {

            throw new Error(
                "The backend response is missing evaluation findings."
            );
        }

        currentResult = result;

        displayResults(result);

    } catch (error) {

        errorMessage.textContent =
            `Evaluation error: ${error.message}`;

    } finally {

        evaluateButton.disabled = false;
        evaluateButton.textContent = "Evaluate Accessibility";
        loadingMessage.hidden = true;
    }
});


// ==========================================
// DISPLAY EVALUATION RESULTS
// ==========================================

function displayResults(result) {

    document.getElementById("results").hidden = false;

    document.getElementById("result-game").textContent =
        result.game_name;

    document.getElementById("rules-assessed").textContent =
        `${result.rules_assessed ?? 0}/${result.rules_total ?? 10}`;

    document.getElementById("total-issues").textContent =
        result.total_issues ?? result.findings.length;

    document.getElementById("high-priority").textContent =
        result.high_priority ??
        result.findings.filter(
            item => item.severity === "High"
        ).length;

    document.getElementById("execution-time").textContent =
        `${result.execution_time ?? "N/A"} s`;

    const unknownRules = result.unknown_rules;

    document.getElementById("unknown-rules").textContent =
        Array.isArray(unknownRules)
            ? unknownRules.length
                ? `Rules not assessed: ${unknownRules.join(", ")}`
                : "All rules were assessed."
            : "Rule coverage was not provided by the backend.";

    displayCategories(result.findings);

    displayMediaEvidence(result.media_evidence);

    displayFindings(result.findings);

    document.getElementById("results").scrollIntoView({
        behavior: "smooth"
    });
}


// ==========================================
// CATEGORY SUMMARY
// ==========================================

function displayCategories(findings) {

    const container =
        document.getElementById("category-summary");

    container.replaceChildren();

    const categories = {
        Visual: 0,
        Audio: 0,
        Controls: 0,
        Gameplay: 0,
        Text: 0
    };

    findings.forEach(finding => {

        if (Object.hasOwn(categories, finding.category)) {

            categories[finding.category]++;
        }
    });

    const total = Math.max(findings.length, 1);

    Object.entries(categories).forEach(([category, count]) => {

        const row = document.createElement("div");
        row.className = "category-row";

        const label = document.createElement("span");
        label.textContent = category;

        const track = document.createElement("div");
        track.className = "category-track";

        const fill = document.createElement("div");
        fill.className = "category-fill";

        fill.style.width = `${count / total * 100}%`;

        const number = document.createElement("span");
        number.textContent = count;

        track.appendChild(fill);
        row.append(label, track, number);

        container.appendChild(row);
    });
}


// ==========================================
// DISPLAY MULTIMEDIA EVIDENCE
// ==========================================

function displayMediaEvidence(evidence) {

    const container =
        document.getElementById("media-evidence");

    container.replaceChildren();

    if (!Array.isArray(evidence) || evidence.length === 0) {

        const message = document.createElement("p");

        message.textContent =
            "No automatic multimedia measurements were returned.";

        container.appendChild(message);

        return;
    }

    evidence.forEach(item => {

        const card = document.createElement("div");
        card.className = "evidence-card";

        const heading = document.createElement("strong");

        heading.textContent =
            item.source || "Multimedia evidence";

        const description = document.createElement("p");

        description.textContent =
            item.description ||
            JSON.stringify(item);

        card.append(heading, description);

        container.appendChild(card);
    });
}


// ==========================================
// DISPLAY ACCESSIBILITY FINDINGS
// ==========================================

function displayFindings(findings) {

    const container =
        document.getElementById("findings");

    container.replaceChildren();

    if (findings.length === 0) {

        const message = document.createElement("p");

        message.textContent =
            "No accessibility issues were identified from the assessed facts. Unknown conditions may require further evaluation.";

        container.appendChild(message);

        return;
    }

    findings.forEach(finding => {

        const card = document.createElement("article");

        card.className =
            `finding ${String(finding.severity || "").toLowerCase()}`;

        const title = document.createElement("h3");

        title.textContent =
            `${finding.rule_id}: ${finding.issue}`;

        const category = document.createElement("p");

        category.textContent =
            `Category: ${finding.category}`;

        const severity = document.createElement("p");

        severity.className = "severity";

        severity.textContent =
            `Priority: ${finding.severity}`;

        const recommendation = document.createElement("p");

        recommendation.textContent =
            `Recommendation: ${finding.recommendation}`;

        const evidence = document.createElement("p");

        const evidenceText =
            typeof finding.evidence === "object"
                ? JSON.stringify(finding.evidence)
                : finding.evidence;

        evidence.textContent =
            `Supporting evidence: ${evidenceText || "Not provided"}`;

        card.append(
            title,
            category,
            severity,
            recommendation,
            evidence
        );

        card.appendChild(createExpertReview(finding));

        container.appendChild(card);
    });
}


// ==========================================
// EXPERT REVIEW
// ==========================================

function createExpertReview(finding) {

    const section = document.createElement("div");

    section.className = "review-section";

    const label = document.createElement("label");

    label.textContent = "Expert Review";

    const select = document.createElement("select");

    select.id = `review-${finding.rule_id}`;

    label.htmlFor = select.id;

    [
        ["pending", "Pending review"],
        ["confirmed", "Confirm finding"],
        ["dismissed", "Dismiss false positive"],
        ["further_review", "Requires further review"]
    ].forEach(([value, text]) => {

        const option = document.createElement("option");

        option.value = value;
        option.textContent = text;

        select.appendChild(option);
    });

    const notesLabel = document.createElement("label");

    notesLabel.textContent = "Review Notes";

    const notes = document.createElement("textarea");

    notes.id = `notes-${finding.rule_id}`;

    notesLabel.htmlFor = notes.id;

    notes.rows = 2;

    notes.placeholder =
        "Explain your decision or suggested improvement.";

    function saveReview() {

        expertReviews[finding.rule_id] = {
            status: select.value,
            notes: notes.value
        };
    }

    select.addEventListener("change", saveReview);
    notes.addEventListener("input", saveReview);

    saveReview();

    section.append(label, select, notesLabel, notes);

    return section;
}


// ==========================================
// DOWNLOAD EVALUATION REPORT
// ==========================================

document.getElementById("download-button")
    .addEventListener("click", () => {

        if (!currentResult) return;

        const result = currentResult;

        const lines = [
            "GAME ACCESSIBILITY EVALUATION REPORT",
            "CIS4930 - Multimedia Expert Systems",
            "",
            `Game: ${result.game_name}`,
            `Date: ${new Date().toLocaleString()}`,
            `Rules assessed: ${result.rules_assessed ?? "N/A"}/${result.rules_total ?? 10}`,
            `Issues identified: ${result.total_issues ?? result.findings.length}`,
            `Processing time: ${result.execution_time ?? "N/A"} seconds`,
            `Unassessed rules: ${(result.unknown_rules || []).join(", ") || "None reported"}`,
            "",
            "MULTIMEDIA EVIDENCE",
            "--------------------------------"
        ];

        (result.media_evidence || []).forEach(item => {

            lines.push(
                `${item.source || "Media"}: ${item.description || JSON.stringify(item)}`
            );
        });

        lines.push("", "ACCESSIBILITY FINDINGS");

        result.findings.forEach(finding => {

            const review = expertReviews[finding.rule_id];

            lines.push(
                "",
                "--------------------------------",
                `${finding.rule_id}: ${finding.issue}`,
                `Category: ${finding.category}`,
                `Severity: ${finding.severity}`,
                `Recommendation: ${finding.recommendation}`,
                `Evidence: ${JSON.stringify(finding.evidence ?? null)}`,
                `Expert review: ${review?.status || "pending"}`,
                `Review notes: ${review?.notes || "None"}`
            );
        });

        lines.push(
            "",
            "This report identifies potential accessibility barriers.",
            "It is not a formal accessibility certification.",
            "",
            "Developed by:",
            "Amber Nguyen, Isaac Zeng, Caleb Schutz,",
            "Anthony Johnson, Connor Patchen"
        );

        const blob = new Blob(
            [lines.join("\n")],
            { type: "text/plain;charset=utf-8" }
        );

        const url = URL.createObjectURL(blob);

        const link = document.createElement("a");

        const safeName = String(result.game_name)
            .replace(/[^a-zA-Z0-9_-]/g, "_")
            .slice(0, 80);

        link.href = url;

        link.download =
            `${safeName}_accessibility_report.txt`;

        document.body.appendChild(link);

        link.click();

        link.remove();

        setTimeout(() => URL.revokeObjectURL(url), 1000);
    });


// ==========================================
// PRINT OR SAVE RESULTS AS PDF
// ==========================================

document.getElementById("print-button")
    .addEventListener("click", () => {

        if (currentResult) {

            window.print();
        }
    });


// ==========================================
// RESET FORM
// ==========================================

form.addEventListener("reset", () => {

    setTimeout(() => {

        ["image", "video", "audio", "text"].forEach(type => {

            clearPreview(type);

            const status =
                document.getElementById(`${type}-status`);

            status.textContent = "No file selected";
            status.className = "file-status";
        });

        updateProgress();

        currentResult = null;
        expertReviews = {};

        errorMessage.textContent = "";

        document.getElementById("results").hidden = true;

    }, 0);
});
