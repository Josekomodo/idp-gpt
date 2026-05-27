# Local IDP

Small local document-processing flow for exam correction with OpenAI. It is
intentionally separate from the enterprise AWS accelerator and does not import
AWS, Bedrock, Textract, AppSync, S3, DynamoDB, CloudWatch, BDA, Step Functions,
Cognito, CloudFront, or UI modules.

The local flow is:

```text
document + explicit config
  -> local page rendering
  -> OpenAI OCR
  -> structured extraction
  -> assessment / verification
  -> rubric grading + deterministic rules
  -> JSON artifacts + Markdown report
```

There is no classification phase. Every document is processed with the config
you pass in `--config`.

## Install

```bash
pip install -e ./local_idp
```

## Configure the OpenAI Key

Edit `local_idp/.env` and put your key there:

```env
OPENAI_API_KEY=sk-...
```

The CLI loads environment variables in this order:

1. The file passed with `--env`, if any.
2. `.env` in the current directory or any parent directory.
3. `local_idp/.env`.

Existing environment variables are not overwritten. This means you can also set
`OPENAI_API_KEY` directly in your shell if you prefer.

## Correct an Exam

```bash
idp-local correct ^
  --input ./exam.pdf ^
  --config ./local_idp/examples/configs/exams/matematicas_final_v1.yaml ^
  --output ./runs/exam_001
```

On macOS/Linux:

```bash
idp-local correct \
  --input ./exam.pdf \
  --config ./local_idp/examples/configs/exams/matematicas_final_v1.yaml \
  --output ./runs/exam_001
```

You can also point to a different key file:

```bash
idp-local correct --env ./.env.local --input ./exam.pdf --config ./config.yaml --output ./runs/exam_001
```

## Generate a Draft Config From a Corrected Exam

If you already have a solved or teacher-corrected exam, you can ask the local
tool to generate a first YAML config:

```bash
idp-local create-config ^
  --solved-exam ./examen_corregido.pdf ^
  --output ./configs/exams/fyq_1bach_tema1.yaml ^
  --exam-id fyq_1bach_tema1 ^
  --subject "Fisica y Quimica" ^
  --level "1 Bachillerato"
```

On macOS/Linux:

```bash
idp-local create-config \
  --solved-exam ./examen_corregido.pdf \
  --output ./configs/exams/fyq_1bach_tema1.yaml \
  --exam-id fyq_1bach_tema1 \
  --subject "Fisica y Quimica" \
  --level "1 Bachillerato"
```

The command runs local page rendering, OpenAI OCR, and OpenAI structured config
discovery. It writes:

```text
configs/exams/
  fyq_1bach_tema1.yaml          # draft config used by idp-local correct
  fyq_1bach_tema1.discovery.md  # review notes and warnings
```

You can also pass a directory to `--output`; the file name will be derived from
`--exam-id`:

```bash
idp-local create-config --solved-exam ./examen_corregido.pdf --exam-id fyq_1bach_tema1 --output ./configs/exams/
```

The generated config is intentionally a draft. Review it before using it to
grade a batch of exams, especially for Physics and Chemistry questions where
equivalent formulas, units, rounding, and partial reasoning matter. The tool is
conservative: short objective answers become `exact` questions, while
calculations and open answers become `rubric` questions.

## What Happens When You Process a Document

1. **Input loading**
   - PDF files are rendered locally into one image per page.
   - PNG/JPG files are treated as a one-page document.
   - Images are stored under `page_images/` inside the output folder.

2. **OCR with OpenAI**
   - Each page image is sent to OpenAI using the OCR prompt.
   - The model returns clean page text and warnings.
   - The result is written to `pages.json`.

3. **Structured extraction**
   - The config defines student fields and exam questions.
   - The OCR text is sent to OpenAI with a JSON Schema generated from the config.
   - The model returns `fields`, `answers`, evidence snippets, and a compatibility score.
   - If `compatibility.score < 0.5`, processing fails because the document probably does not match the selected config.
   - The result is written to `extraction.json`.

4. **Assessment**
   - The system asks OpenAI to verify extraction confidence.
   - It adds deterministic warnings for missing required fields and missing answers.
   - The result is written to `assessment.json`.

5. **Correction**
   - Exact questions are graded locally by comparing normalized text.
   - Rubric questions are graded by OpenAI criterion by criterion.
   - The final `total_score` is always calculated locally from question grades.
   - The model is never trusted to invent the final total.

6. **Rules**
   - Deterministic rules run after grading.
   - Supported v1 rule types: `required_field`, `numeric_range`, `exact`, `one_of`.
   - Rule results are included in `grading.json` and `report.md`.

## Output Files

Each run writes these files:

```text
runs/exam_001/
  page_images/       # local rendered page images
  pages.json         # OCR text per page
  extraction.json    # extracted student fields and answers
  assessment.json    # confidence, evidence and warnings
  grading.json       # score, rubric details and rule results
  report.md          # readable correction report
```

## Where Configurations Live

Example configs live in:

```text
local_idp/examples/configs/exams/
```

The included example is:

```text
local_idp/examples/configs/exams/matematicas_final_v1.yaml
```

You can create your own config anywhere and pass it with `--config`. A practical
layout is:

```text
configs/exams/
  matematicas_final_v1.yaml
  historia_tema_3_v1.yaml
  fisica_recuperacion_v2.yaml
```

The `create-config` command can write directly into this folder. A typical
workflow is:

```bash
idp-local create-config --solved-exam ./soluciones/fyq_tema1_corregido.pdf --exam-id fyq_tema1_v1 --output ./configs/exams/
idp-local correct --input ./alumnos/alumno_001.pdf --config ./configs/exams/fyq_tema1_v1.yaml --output ./runs/alumno_001
```

## Config Format

Minimal example:

```yaml
id: matematicas_final_v1
language: es
models:
  ocr: gpt-5.4-mini
  extraction: gpt-5.4-mini
  grading: gpt-5.4-mini

fields:
  student_name:
    type: string
    required: true
    description: Nombre completo del alumno.
  student_id:
    type: string
    required: false
    description: Identificador opcional del alumno.

questions:
  - id: q1
    max_points: 2
    type: exact
    prompt: "Resultado de 2 + 2"
    expected_answer: "4"
  - id: q2
    max_points: 4
    type: rubric
    prompt: "Explica el teorema de Pitagoras"
    rubric:
      - id: formula
        points: 1
        description: "Incluye a^2 + b^2 = c^2"
      - id: explanation
        points: 3
        description: "Explica correctamente cuando se aplica"

rules:
  - id: required_student_name
    type: required_field
    path: student_name
  - id: total_score_range
    type: numeric_range
    path: total_score
    min: 0
    max: 6
```

### `models`

Controls which OpenAI model is used by each phase:

- `ocr`: page OCR.
- `extraction`: structured extraction and assessment.
- `grading`: rubric grading.

Default when omitted: `gpt-5.4-mini`.

### `fields`

Student-level data to extract once per exam. These values are available to
rules by their plain name, for example `student_name`.

Supported field types in v1 map directly to JSON Schema basics:

- `string`
- `number`
- `integer`
- `boolean`
- `array`
- `object`

### `questions`

Each question must define:

- `id`: stable identifier used in outputs.
- `max_points`: maximum score for the question.
- `type`: `exact` or `rubric`.
- `prompt`: what the question asks.

For `exact`, add `expected_answer`. The comparison is local and normalizes
spacing/case.

For `rubric`, add `rubric` items with `id`, `points`, and `description`.
OpenAI grades each criterion, but the code clamps each criterion to its
configured max points.

### `rules`

Rules are local checks. Supported v1 types:

- `required_field`: passes when the configured path is non-empty.
- `numeric_range`: passes when the value is between `min` and `max`.
- `exact`: passes when the value equals `expected` after text normalization.
- `one_of`: passes when the value is one of `options`.

Paths can refer to:

- `student_name`
- `fields.student_name`
- `total_score`
- `max_score`

## Development Checks

Run tests without requiring an OpenAI key:

```bash
$env:PYTHONPATH='local_idp/src'; python -m unittest discover -s local_idp/tests -v
```

Compile/import check:

```bash
$env:PYTHONPATH='local_idp/src'; python -m compileall -q local_idp/src local_idp/tests
```

## Current v1 Boundaries

- No frontend.
- No AWS services.
- No document classification.
- No BDA or Textract.
- No metric collection.
- No persistence beyond local output folders.
- No human review workflow.
- Integration tests with real OpenAI calls are intentionally not run unless you execute the CLI with a real key.
