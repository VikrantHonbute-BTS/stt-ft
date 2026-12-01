# Automated Custom STT Dataset Creation using AWS S3 and Azure Speech Service

**Project context document**\
**Status:** Solution understanding and proposed design\
**Last updated:** 11 November 2026

------------------------------------------------------------------------

## 1. Project overview

### 1.1 What are we building?

The project is an automation workflow that takes **human-corrected,
split call-audio chunks and their correct transcripts from AWS S3**,
prepares them in the format required by Microsoft Azure AI Speech Custom
Speech, and submits them to Azure so they can be used as Custom Speech
training or testing data.

The goal is to reduce manual work involved in preparing and uploading
corrected speech data.

At a high level:

1.  A user selects a date or processing batch.
2.  The application finds the corresponding corrected audio chunks and
    transcript information in AWS S3.
3.  It validates that every audio chunk has a corresponding
    human-corrected transcript.
4.  It identifies which audio/transcript pairs are new or have changed
    since the last successful run.
5.  It packages eligible data into the ZIP structure required by the
    Azure Custom Speech API.
6.  It submits the data to Azure Speech.
7.  It checks whether Azure has finished processing the submitted
    dataset.
8.  It records the outcome so the same data is not accidentally
    submitted again.
9.  It reports the result to the user.

This is primarily a **dataset preparation and ingestion automation
project**. It does not automatically mean that the application will
train, deploy, or switch the live speech recognition model. Those are
separate stages unless the project scope is expanded.

### 1.2 Why is this needed?

Speech-to-text systems can make mistakes when recognizing calls. For
example:

-   A customer's name may be recognized incorrectly.
-   A financial product name may be converted into unrelated words.
-   A regional-language word may be transcribed incorrectly.
-   English and another language may be mixed in the same sentence.
-   Domain-specific terms, abbreviations, or organization names may be
    misunderstood.
-   Audio quality, background noise, accents, and telephony compression
    may affect recognition.

Human reviewers can correct the transcript. Those corrected examples can
then be used to improve or evaluate a Custom Speech model.

The automation connects the human correction process to Azure's dataset
workflow.

### 1.3 Main objective

Create a repeatable process that:

-   Uses corrected split audio, not the original full call as the
    primary training input.
-   Preserves the exact relationship between each audio chunk and its
    corrected transcript.
-   Supports date-wise or batch-wise processing.
-   Avoids resubmitting data that has already been successfully
    processed.
-   Reports validation errors and Azure processing failures clearly.
-   Can be triggered through a simple API or application interface.
-   Can later be extended for scheduled or fully automated processing.

------------------------------------------------------------------------

## 2. Speech and Custom STT concepts

### 2.1 What is STT?

STT means **Speech-to-Text**. It is technology that converts spoken
audio into written text.

Example:

-   Audio: a customer says, "I want to know about my loan application."
-   STT output: `I want to know about my loan application.`

A speech recognition model listens to audio and predicts the words
spoken.

### 2.2 What is Custom Speech?

Azure AI Speech provides speech recognition capabilities. Custom Speech
allows an organization to adapt speech recognition for its own domain
and data.

A general speech model may not recognize company-specific words, product
names, employee names, regional terms, or domain-specific vocabulary
accurately. Custom Speech provides a way to use suitable domain data to
improve recognition for the target scenario.

### 2.3 What is a dataset?

A dataset is a collection of examples used for a machine-learning task.

For this project, the relevant examples are:

-   An audio file containing a speech segment.
-   The correct human-written transcript for that exact audio segment.

Conceptually:

  Audio file            Correct transcript
  --------------------- ------------------------------------------
  `call001_part1.wav`   `I want to check my loan status.`
  `call001_part2.wav`   `Please tell me the application number.`
  `call002_part1.wav`   `My name is Rahul Sharma.`

The audio and transcript must correspond exactly. A transcript from a
different chunk makes the training example incorrect.

### 2.4 Dataset creation is not the same as model training

These stages should be treated separately:

1.  **Prepare data:** collect and validate audio/transcript pairs.
2.  **Create or upload a dataset:** submit the prepared data to Azure.
3.  **Train a Custom Speech model:** select suitable datasets and start
    training, if this is in scope.
4.  **Evaluate the model:** compare recognition results against correct
    reference transcripts.
5.  **Deploy the model:** make a trained model available to an
    application, if approved.
6.  **Use and monitor it:** integrate the deployed model into the speech
    application and monitor quality.

The current project understanding focuses on stages 1 and 2. Confirm
with the project mentor whether training, evaluation, and deployment are
also part of the assignment.

------------------------------------------------------------------------

## 3. Current understanding of the source data

### 3.1 AWS S3 layout described so far

There is one S3 bucket. Inside it there is one main folder, and inside
that main folder there are two folders:

1.  **Original recordings folder**
    -   Contains full, unsplit call recordings.
    -   These are the original source calls.
    -   They are not the primary input to the current corrected-dataset
        workflow.
2.  **Corrected recordings folder**
    -   Contains audio chunks that have already been split from calls.
    -   Contains a `transcript.txt` file with the correct human
        transcripts.
    -   The transcript information identifies the audio filename/part
        and its corresponding corrected text.

The important distinction is that the application should use the
**corrected split audio chunks and their matching transcripts**. It
should not extract or split the original recordings again unless the
requirement changes.

### 3.2 Proposed structure for discussion

The exact date-wise layout has not yet been confirmed. A possible
structure is:

``` text
S3 bucket/
└── Main_Folder/
    ├── Original_Recordings/
    │   ├── full_call_001.wav
    │   └── full_call_002.wav
    │
    └── Corrected_Recordings/
        ├── 2026-11-10/
        │   ├── call001_part1.wav
        │   ├── call001_part2.wav
        │   └── transcript.txt
        │
        └── 2026-11-11/
            ├── call002_part1.wav
            └── transcript.txt
```

**This is an illustrative proposal, not a confirmed S3 layout.** The
actual folder names, date placement, and transcript-file arrangement
must be checked against the real bucket.

### 3.3 What does the date represent?

This is an important business rule to confirm.

A date folder could represent:

-   The date on which the original customer call happened.
-   The date on which a human corrected the transcript.
-   The date on which the corrected data was uploaded to S3.
-   The date/batch that is ready for Custom Speech processing.

These dates can differ. For example, a call from 10 November might be
corrected and uploaded on 12 November.

For incremental processing, the most useful date is usually the date or
batch under which the corrected data becomes **ready for processing**.
Otherwise, late corrections to older calls could be missed.

The application should follow the organization's actual data ownership
and folder convention rather than deciding this independently.

### 3.4 Transcript file format

The transcript file is understood to contain the audio filename/part and
the corresponding correct transcript. The exact syntax has not yet been
confirmed.

For example, it might conceptually contain:

``` text
call001_part1.wav | I want to know my loan status.
call001_part2.wav | Please share the application number.
```

This is only an example. Do not assume that the real file uses a pipe,
comma, tab, JSON, or any other delimiter until the actual file is
inspected.

Before implementation, obtain a real, representative `transcript.txt`
and confirm:

-   How each audio filename is written.
-   How the transcript is separated from the filename.
-   Whether each record occupies one line.
-   Whether transcripts can contain punctuation or delimiter characters.
-   Whether blank lines or comments are allowed.
-   Whether Unicode and mixed-language text are present.
-   Whether the transcript includes a speaker label or other metadata.
-   Whether the same audio filename can appear more than once.
-   Whether a transcript can span multiple lines.

The parser must follow the real format. It must not guess which
transcript belongs to which audio file.

### 3.5 Original recordings versus corrected chunks

  -----------------------------------------------------------------------
  Data                                Purpose in the current workflow
  ----------------------------------- -----------------------------------
  Original full call recording        Source/reference recording; not the
                                      primary dataset input

  Corrected split audio chunk         Audio example to submit

  Human-corrected transcript          Ground-truth text paired with that
                                      chunk

  `transcript.txt`                    Mapping between chunk filenames and
                                      correct transcripts
  -----------------------------------------------------------------------

The application should not split the original recordings again because
the corrected chunks already exist.

------------------------------------------------------------------------

## 4. End-to-end business workflow

The intended workflow is:

### Step 1: Human correction is completed

The upstream human process reviews calls, identifies incorrect STT
segments, splits the relevant audio into chunks, and prepares corrected
transcripts.

This human correction process is an input to this automation. The
current application does not need to perform the human transcription
itself.

### Step 2: Corrected data is uploaded to S3

The corrected audio chunks and transcript information are placed in the
corrected-recordings area of the S3 bucket.

The upstream team should follow a consistent naming and folder
convention.

### Step 3: User selects a date or batch

A user supplies a date or batch identifier to the application.

For example, the user may request processing for `2026-11-11`.

The date is used to identify the relevant corrected-data prefix in S3.
The exact prefix construction depends on the confirmed bucket layout.

### Step 4: Application discovers the data

The application lists objects under the relevant S3 prefix and
identifies:

-   The transcript file.
-   The audio chunk files.
-   Any metadata or readiness marker required by the agreed process.

It should not scan the original recordings folder as the source of
corrected training examples.

### Step 5: Application reads and parses transcripts

The application reads the transcript file and converts its records into
structured mappings.

Conceptually:

``` python
[
    {
        "audio_file": "call001_part1.wav",
        "transcript": "I want to know my loan status."
    },
    {
        "audio_file": "call001_part2.wav",
        "transcript": "Please share the application number."
    }
]
```

The structure above is an internal representation, not a requirement for
the actual transcript-file format.

### Step 6: Validation

Before preparing a dataset, the application validates that:

-   The transcript file exists.
-   The transcript file can be decoded and parsed.
-   Each referenced audio file exists in the expected S3 location.
-   Each audio file has a non-empty transcript.
-   There are no duplicate or conflicting mappings.
-   The audio file has an allowed format.
-   The file is not empty or obviously invalid.
-   The data is in a state that is ready for processing.

Invalid records should be reported. They should not silently be paired
with another transcript or uploaded as if they were valid.

### Step 7: Incremental-processing check

The application checks which audio/transcript pairs have already been
successfully submitted and processed.

Only new or changed pairs should be included in a new submission.

This is essential because the same date may be processed more than once,
or additional corrected data may arrive later.

### Step 8: Prepare the Azure-compatible ZIP

The application packages eligible audio and transcript information in
the exact structure and metadata format required by the applicable Azure
Custom Speech API.

The ZIP structure must be based on current Microsoft documentation for
the selected API version and dataset type. It must not be guessed.

### Step 9: Submit to Azure Speech

The application authenticates to the correct Azure Speech resource and
submits the prepared data using the supported Custom Speech dataset
operation.

The exact API operation, endpoint, authentication method, dataset kind,
and required content format must be verified against the resource's
region and current API version.

### Step 10: Check Azure processing status

An accepted upload request does not necessarily mean that Azure has
finished processing the dataset.

The application should retain the Azure operation/dataset identifier and
check the resource status until it reaches a terminal state, such as
successful completion or failure.

### Step 11: Update processing history

After Azure confirms successful processing, the application records the
processed items and the corresponding Azure dataset/operation
information.

Failed or incomplete submissions must not be marked as successfully
processed.

### Step 12: Return a report

The application returns a clear result, such as:

-   Date/batch requested.
-   Number of transcript records found.
-   Number of valid audio/transcript pairs.
-   Number of already processed pairs skipped.
-   Number of new pairs submitted.
-   Number of invalid records.
-   Azure dataset or operation identifier.
-   Current Azure processing status.
-   Any errors requiring correction.

------------------------------------------------------------------------

## 5. Proposed technical architecture

### 5.1 Main components

  ------------------------------------------------------------------------
  Component                Responsibility          Why it is needed
  ------------------------ ----------------------- -----------------------
  FastAPI                  Exposes HTTP endpoints  Gives users and other
                           to trigger and inspect  systems a standard way
                           processing              to interact with the
                                                   workflow

  Boto3                    Connects Python to AWS  Lists and reads source
                           S3                      objects and stores
                                                   processing history

  Transcript parser        Converts                Preserves the correct
                           transcript-file records mapping
                           into structured         
                           audio/text pairs        

  Validator                Checks files, mappings, Prevents bad data from
                           formats, and content    reaching Azure

  Incremental-processing   Identifies new or       Prevents duplicate
  service                  changed pairs           submissions

  ZIP preparation service  Creates the             Packages the dataset in
                           Azure-required archive  the required format

  Azure Speech service     Creates/submits         Connects the workflow
  client                   datasets and checks     to Azure Custom Speech
                           status                  

  Processing manifest      Stores per-item         Remembers what
                           processing history      succeeded and what
                                                   needs retry

  Logger                   Records execution       Helps troubleshoot and
                           details and failures    audit runs

  Background worker/job    Runs longer processing  Avoids request timeouts
  mechanism                without keeping an HTTP and supports job
                           request open            tracking
  ------------------------------------------------------------------------

### 5.2 High-level flow

``` text
User
  |
  | selects date/batch
  v
FastAPI
  |
  v
S3 discovery service
  |
  v
Read transcript.txt + corrected audio chunks
  |
  v
Parse transcript mappings
  |
  v
Validate audio/transcript pairs
  |
  v
Check processing manifest
  |
  +---- Already successful? ----> Skip
  |
  v
Prepare only new/changed pairs
  |
  v
Create Azure-compatible ZIP
  |
  v
Submit dataset to Azure Speech
  |
  v
Poll/check Azure processing status
  |
  +---- Failed? ----> Record failure and report
  |
  v
Record successful processing in manifest
  |
  v
Return processing report
```

### 5.3 Why FastAPI?

FastAPI is a Python framework for building APIs.

It is suitable here because it can expose endpoints such as:

-   Start processing for a date.
-   Check a job's progress.
-   List datasets created by the application.
-   Check whether the application is healthy.

FastAPI is the **entry point/API layer**. It should not contain every
S3, ZIP, parsing, and Azure implementation detail. Those
responsibilities should be separated into services so the code remains
understandable and testable.

### 5.4 Why Boto3?

Boto3 is the AWS SDK for Python.

It allows the application to:

-   Connect to the configured S3 bucket.
-   List files under a prefix.
-   Read transcript files.
-   Download audio objects when required for ZIP creation.
-   Upload or update a processing manifest.
-   Optionally upload a ZIP to a staging location if that is part of the
    chosen Azure transfer method.

Boto3 does not perform speech recognition or Custom Speech training. It
is used for AWS storage operations.

### 5.5 Why a background job?

Dataset preparation and Azure processing can take longer than a normal
API request.

If the application waits for the entire process inside one HTTP request,
the request may time out or the client may disconnect even though
processing is still running.

A better pattern is:

1.  FastAPI accepts the request.
2.  It creates a job identifier.
3.  A background worker performs the processing.
4.  The user checks the job status using the identifier.

For a small proof of concept, FastAPI `BackgroundTasks` may be enough.
For a production deployment, a separate worker or managed job/queue
service is generally more reliable.

Do not add a queue or scheduler without a requirement. Start with the
simplest execution model that meets the expected volume and reliability
needs.

------------------------------------------------------------------------

## 6. FastAPI endpoint design

A possible initial API design is:

### 6.1 `POST /process-date`

Starts processing for a selected date or batch.

Example request:

``` json
{
  "date": "2026-11-11"
}
```

Example response:

``` json
{
  "job_id": "job-12345",
  "status": "accepted",
  "message": "Processing request accepted."
}
```

The date format and request fields should be finalized after the S3
structure is confirmed.

### 6.2 `GET /jobs/{job_id}`

Returns the status of a processing job.

Example response:

``` json
{
  "job_id": "job-12345",
  "status": "running",
  "date": "2026-11-11",
  "total_pairs_found": 100,
  "valid_pairs": 96,
  "skipped_already_processed": 70,
  "new_pairs_to_submit": 26
}
```

These are illustrative values only.

### 6.3 `GET /datasets`

Lists datasets created by this application, if dataset listing is needed
and supported by the selected Azure API.

### 6.4 `GET /health`

Confirms that the API process is running.

A health endpoint does not prove that AWS and Azure credentials are
valid. A separate dependency/readiness check can be added if operational
requirements need it.

### 6.5 API design considerations

-   Validate the date format.
-   Reject dates outside the permitted processing range if required.
-   Avoid starting duplicate jobs for the same batch at the same time.
-   Return a job identifier quickly.
-   Keep API responses consistent.
-   Do not return credentials, access tokens, or sensitive transcript
    content in logs or error messages.
-   Add authentication and authorization before exposing the API beyond
    a trusted development environment.

------------------------------------------------------------------------

## 7. Transcript parsing and data validation

### 7.1 Why parsing is important

The transcript file is the source of truth for which corrected text
belongs to which audio chunk.

The application must not infer pairings from similar filenames, folder
order, timestamps, or assumptions.

### 7.2 Internal data structure

After parsing, each valid record should become a structured object
containing at least:

-   Audio object key or filename.
-   Correct transcript text.
-   Date/batch identifier.
-   Optional metadata required by Azure.
-   A stable identity or fingerprint used for duplicate detection.

For example:

``` json
{
  "audio_key": "Main_Folder/Corrected_Recordings/2026-11-11/call001_part1.wav",
  "transcript": "I want to know my loan status.",
  "batch_date": "2026-11-11"
}
```

This is an example of an internal representation, not necessarily the
Azure ZIP metadata format.

### 7.3 Validation checks

**Transcript checks**

-   Transcript file exists.
-   Encoding is supported, ideally UTF-8.
-   Each record follows the confirmed syntax.
-   Filename is present.
-   Transcript is present and not just whitespace.
-   Duplicate filenames are detected.
-   Conflicting transcripts for one filename are rejected or sent for
    review.
-   Mixed-language and Unicode characters are preserved.

**Audio checks**

-   The referenced S3 object exists.
-   The object can be read.
-   The file is non-empty.
-   The extension and actual audio encoding are compatible with the
    selected Azure dataset type.
-   Duration, sample rate, channels, and other constraints meet Azure's
    current requirements.
-   Corrupt or unsupported files are reported.

Do not assume that a `.wav` extension guarantees that the file is a
valid or supported WAV encoding.

**Pairing checks**

-   Every accepted transcript entry points to the intended audio object.
-   Every audio file selected for upload has a corresponding transcript
    if the selected dataset type requires one.
-   No transcript is accidentally reused for a different audio chunk.
-   Missing and extra files are reported according to the agreed
    business rule.

### 7.4 Fail fast, but report all useful errors

A useful implementation can collect validation errors for the whole
batch and return a report, rather than stopping at the first bad file.

However, invalid pairs should not be included in the ZIP.

Whether valid pairs can proceed when some pairs are invalid is a
business decision. For example:

-   **Partial-batch mode:** submit valid pairs and report invalid ones.
-   **All-or-nothing mode:** stop the entire batch if any pair is
    invalid.

Confirm which behaviour the mentor expects.

------------------------------------------------------------------------

## 8. Incremental processing: preventing duplicate uploads

### 8.1 Why is this required?

The same date may be selected more than once.

Also, new corrected chunks may be added later to a date that was already
processed.

Without processing history, the application may submit the same data
repeatedly and create duplicate Azure datasets.

### 8.2 What is persistent storage used for?

A small processing manifest stores the history of each audio/transcript
pair.

It answers questions such as:

-   Has this pair already been submitted?
-   Did Azure finish processing it successfully?
-   Which Azure dataset contains it?
-   Did it fail and need a retry?
-   Has the audio or transcript changed since the previous run?

This is not a database for customer records. It is lightweight workflow
state.

### 8.3 Proposed storage choice: JSON manifest in S3

For an initial version, a JSON manifest in S3 may be sufficient. A
separate database is not automatically necessary.

Example conceptual record:

``` json
{
  "items": {
    "call001_part1.wav": {
      "fingerprint": "sha256-value",
      "status": "success",
      "azure_dataset_id": "dataset-001",
      "processed_at": "2026-11-11T10:30:00Z"
    }
  }
}
```

This is an illustrative schema. The final schema should include a stable
object identity and batch information so files with the same filename in
different folders cannot collide.

### 8.4 Why use a fingerprint or hash?

Filename-only tracking is not enough.

Suppose `call001_part1.wav` was uploaded successfully, but a reviewer
later corrects the audio or transcript while keeping the same filename.

If the application checks only the filename, it will incorrectly skip
the updated data.

A fingerprint can be generated from the relevant content, for example:

-   Audio content hash.
-   Normalized transcript content hash.
-   A combined hash of audio and transcript.

If either the audio or transcript changes, the fingerprint changes and
the application can treat the pair as a new version.

### 8.5 Suggested processing statuses

  Status           Meaning
  ---------------- ---------------------------------------
  `discovered`     Pair was found in S3
  `validated`      Pair passed local validation
  `pending`        Pair is waiting for submission
  `submitted`      Azure accepted the submission request
  `processing`     Azure is processing the dataset
  `success`        Azure confirmed successful processing
  `failed`         Submission or Azure processing failed
  `needs_review`   Data is incomplete or inconsistent

The exact statuses can be simplified in the first version.

### 8.6 When should an item be marked successful?

Only after Azure confirms that processing has completed successfully.

Do not mark a pair as successful immediately after:

-   Creating the ZIP.
-   Uploading a ZIP to an intermediate location.
-   Sending the Azure request.
-   Receiving an HTTP success response that only means the request was
    accepted.

The application should retain the Azure operation/dataset identifier and
wait for the final processing result.

### 8.7 Concurrent runs and duplicate protection

Two users could trigger the same date at nearly the same time.

If both read the manifest before either updates it, both may decide that
the same pairs are new.

The production design should prevent this using a suitable lock or
conditional update mechanism. For example, an S3 conditional write or a
separate job-lock mechanism may be considered, depending on the storage
and concurrency requirements.

A JSON manifest is simple, but concurrent read-modify-write operations
need care. If multiple workers or users will process batches
concurrently, consider a more suitable transactional store or
queue-based design.

### 8.8 Retry behaviour

-   Retry transient network errors with bounded exponential backoff.
-   Do not endlessly retry invalid audio or invalid transcript data.
-   Check Azure status before resubmitting a request whose result is
    uncertain.
-   Preserve the Azure operation ID for submissions already accepted.
-   Avoid creating a second dataset just because the client timed out
    after Azure accepted the first request.
-   Record the reason for every failure.

------------------------------------------------------------------------

## 9. ZIP preparation for Azure

### 9.1 Why create a ZIP?

The project requirement is to package the corrected audio and transcript
data into a ZIP archive because the Azure Custom Speech dataset workflow
expects a supported data package or upload mechanism.

The exact archive structure depends on the Azure Custom Speech API
operation and dataset kind being used.

### 9.2 Important: do not guess the ZIP structure

Before implementation, confirm from the current official Microsoft
documentation:

-   The exact dataset type to create.
-   The accepted audio formats and encoding constraints.
-   Whether the operation expects a ZIP archive.
-   Required filenames and directory layout inside the ZIP.
-   Required transcript/manifest file name.
-   Exact metadata schema and delimiter/encoding.
-   Whether a single archive can contain multiple audio/transcript
    pairs.
-   Maximum archive size and file-count limits.
-   Whether the API accepts direct binary upload or requires a content
    URL.
-   API version, region, and resource endpoint requirements.

A ZIP that opens successfully on a computer is not necessarily a valid
Azure Custom Speech dataset.

### 9.3 General ZIP creation process

Once the official format is confirmed:

1.  Identify only new and valid audio/transcript pairs.
2.  Download or stream the required audio objects from S3.
3.  Generate the required metadata/transcript file in the exact
    documented format.
4.  Place files into the required archive paths.
5.  Create the ZIP.
6.  Verify that the ZIP can be opened.
7.  Verify that every expected audio file is present.
8.  Verify that the metadata references the correct files.
9.  Record the archive checksum and batch details for troubleshooting.
10. Submit it using the selected Azure API method.

### 9.4 Temporary files

ZIP creation may require temporary disk space.

The application should:

-   Use a controlled temporary directory.
-   Avoid storing customer audio indefinitely on the application server.
-   Delete temporary files after successful submission or after a
    defined retention period.
-   Clean up files after failures where safe.
-   Ensure temporary files are not exposed through a public web
    directory.
-   Set size limits and monitor available disk space.

For large datasets, consider streaming or a managed staging location
rather than downloading everything into memory.

### 9.5 ZIP size and batching

If a date contains more data than Azure's supported archive or request
limits, the application may need to split the data into multiple
submission batches.

Batching must preserve correct audio/transcript mappings and record each
Azure dataset separately.

Do not choose a batch size until the actual Azure limits, expected daily
volume, and network constraints are known.

------------------------------------------------------------------------

## 10. Azure Speech integration

### 10.1 Azure resources and configuration

The application needs access to the correct Azure Speech resource and
the appropriate Custom Speech capability.

Configuration may include:

-   Azure Speech resource endpoint.
-   Region.
-   API version.
-   Authentication method or key, depending on company policy.
-   Dataset kind and locale.
-   Any project/resource identifiers required by the selected API.
-   Secure storage for credentials.

Use the resource and environment provided by the company. Do not create
a new Azure resource without approval.

### 10.2 Authentication and secrets

Credentials must not be hardcoded in Python files or committed to Git.

Use the company's approved secret-management approach, such as
environment variables for local development and a managed secret store
or managed identity where supported in deployment.

The exact authentication method must match the Azure API and company
security policy.

### 10.3 Dataset submission lifecycle

Conceptually, Azure integration involves:

1.  Build a valid dataset package.
2.  Submit a dataset creation/upload request.
3.  Receive a dataset or operation identifier.
4.  Check the operation status.
5.  Handle success or failure.
6.  Store the final Azure identifiers and status.

The exact endpoint and request payload must be taken from the current
official documentation for the selected API version. Do not copy an old
example without checking that it matches the company's resource and API.

### 10.4 Direct upload versus content URL

The selected Azure API may support a direct upload request, or it may
require Azure to access the dataset through a content URL.

If a content URL is required, the application may need to stage the ZIP
in an approved location and provide a secure, time-limited URL, such as
an appropriately scoped SAS URL where supported.

This is an implementation decision that must be verified against the
exact API operation. Do not assume that Azure can read a private AWS S3
object directly, or that a local ZIP path can be passed to Azure.

### 10.5 Dataset processing status

The application must distinguish between:

-   Request accepted.
-   Dataset upload completed.
-   Dataset processing in progress.
-   Dataset processing succeeded.
-   Dataset processing failed.

The application should poll at a reasonable interval, respect retry
guidance and rate limits, and stop when a terminal state is reached.

For long-running processing, status polling should happen in a worker,
not by holding the original HTTP request open.

### 10.6 Dataset creation versus adding to an existing dataset

Do not assume that creating a new Azure dataset appends its files to an
existing dataset.

The design should establish whether each submission creates a separate
dataset. If so, multiple datasets may later be selected for model
training, subject to Azure's supported workflow.

If the business requirement is to maintain one growing dataset, confirm
whether the selected Azure API supports the desired update/append
operation. Do not build an append workflow based on assumption.

### 10.7 Model training is a separate decision

After datasets are available, a Custom Speech model may be trained using
selected training data and evaluated using suitable test data.

Before automating training, confirm:

-   Whether training is part of this assignment.
-   Which dataset types are required.
-   Which locale/model configuration is used.
-   Who approves training.
-   Whether a human review or evaluation gate is required.
-   How the new model is tested before production use.
-   Who controls deployment or promotion of the model.

The dataset-ingestion application should not automatically replace a
production model unless explicitly approved.

------------------------------------------------------------------------

## 11. Scheduling and user-triggered processing

There are two possible operating modes.

### 11.1 Manual date/batch trigger

A user selects a date and triggers processing.

In this mode:

-   FastAPI receives the date.
-   The application processes the corresponding S3 prefix.
-   No scheduler is required for the initial implementation.

This matches the latest described mentor discussion, but it still needs
confirmation.

### 11.2 Scheduled processing

A scheduled job runs at a configured time and processes ready batches.

If this is required, the scheduler should trigger the processing
workflow rather than place all processing logic inside the scheduler.

For a cloud deployment, a managed scheduler or job trigger may be more
reliable than running an in-process scheduler inside every FastAPI
instance.

### 11.3 Readiness of the source data

The application must not process a folder while humans are still
uploading audio or editing the transcript.

Possible readiness approaches include:

-   User manually triggers processing only after confirming the batch is
    complete.
-   Upstream process writes a `_READY` marker after all files are
    uploaded.
-   An upstream manifest marks the batch as complete.
-   A controlled status field identifies the batch as ready.

The chosen method should be agreed with the team.

------------------------------------------------------------------------

## 12. Error handling and operational reliability

The application should handle errors at each stage.

  -----------------------------------------------------------------------
  Stage                   Example problem         Expected handling
  ----------------------- ----------------------- -----------------------
  Request                 Invalid date            Return a validation
                                                  error

  S3 discovery            Prefix does not exist   Report no matching
                                                  batch

  S3 access               Permission denied       Log a safe error and
                                                  stop the affected job

  Transcript parsing      Invalid format          Report the affected
                                                  line/record

  Audio validation        Missing or corrupt file Exclude or stop
                                                  according to batch
                                                  policy

  ZIP creation            Disk full or archive    Fail safely and clean
                          error                   temporary files

  Azure submission        Authentication or       Record error; do not
                          request error           mark success

  Azure processing        Dataset rejected        Store Azure error
                                                  details safely

  Status polling          Temporary network       Retry with limits
                          failure                 

  Manifest update         Write conflict          Re-read/reconcile; do
                                                  not overwrite newer
                                                  state

  Worker restart          Job interrupted         Resume or reconcile
                                                  using persisted job and
                                                  Azure identifiers
  -----------------------------------------------------------------------

### 12.1 Idempotency

Idempotency means that repeating the same request should not cause the
same successful work to happen again.

For this project, it means:

-   A previously successful audio/transcript version should be skipped.
-   A failed item can be retried safely.
-   An already accepted Azure operation should be checked before a new
    submission is created.
-   Repeating a date request should not create duplicate datasets for
    unchanged data.

### 12.2 Logging

Log useful operational details:

-   Job ID.
-   Batch/date.
-   Processing stage.
-   Number of objects discovered.
-   Number of valid, invalid, skipped, and submitted pairs.
-   Azure dataset/operation ID.
-   Duration of each stage.
-   Error category and safe diagnostic information.

Avoid logging:

-   Azure keys or access tokens.
-   AWS secret keys.
-   Full customer conversations unless explicitly approved.
-   Sensitive personal information that is not needed for debugging.

### 12.3 Monitoring

Useful operational metrics include:

-   Jobs started, completed, and failed.
-   Audio/transcript pairs discovered.
-   Invalid pairs.
-   Pairs skipped as already processed.
-   Dataset submissions.
-   Azure processing success/failure.
-   Average processing duration.
-   Retry counts.
-   ZIP size and temporary storage usage.

The company may already have a logging/monitoring platform. Use the
approved platform rather than adding a new one unnecessarily.

------------------------------------------------------------------------

## 13. Security and data protection

Call recordings and transcripts may contain customer information. Treat
them as sensitive business data.

Important controls:

-   Use least-privilege AWS IAM permissions.
-   Grant access only to the required S3 bucket and prefixes.
-   Use the approved Azure resource and authentication method.
-   Store secrets outside source code.
-   Use encrypted storage and secure transport.
-   Restrict access to ZIP files and temporary audio.
-   Do not make S3 objects or staging URLs public.
-   If SAS URLs are used, scope them narrowly and set short expiry
    times.
-   Avoid exposing transcript text in API responses and logs.
-   Apply the organization's retention and deletion policy.
-   Restrict who can trigger processing and inspect job results.
-   Follow company rules for moving customer data between AWS and Azure.

Cross-cloud data movement from AWS to Azure should be approved by the
organization's security and infrastructure teams.

------------------------------------------------------------------------

## 14. Suggested code organization

A possible maintainable project structure is:

``` text
custom-stt-automation/
│
├── app/
│   ├── main.py
│   ├── config.py
│   │
│   ├── api/
│   │   └── routes/
│   │       ├── processing.py
│   │       ├── jobs.py
│   │       └── health.py
│   │
│   ├── services/
│   │   ├── s3_service.py
│   │   ├── discovery_service.py
│   │   ├── transcript_service.py
│   │   ├── validation_service.py
│   │   ├── manifest_service.py
│   │   ├── incremental_service.py
│   │   ├── zip_service.py
│   │   └── azure_speech_service.py
│   │
│   ├── workers/
│   │   └── processing_worker.py
│   │
│   ├── models/
│   │   ├── requests.py
│   │   └── processing.py
│   │
│   └── utils/
│       ├── logger.py
│       └── hashing.py
│
├── tests/
│   ├── test_transcript_parser.py
│   ├── test_validation.py
│   ├── test_incremental.py
│   └── test_zip_creation.py
│
├── temp/
├── logs/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

This is a suggested organization, not a requirement to create every file
on day one. Begin with the modules needed for the first working
end-to-end prototype.

### Responsibility boundaries

-   `main.py`: creates the FastAPI application and registers routes.
-   API route files: validate requests and start/query jobs.
-   `s3_service.py`: S3 interactions only.
-   `transcript_service.py`: parses transcript data.
-   `validation_service.py`: validates pairs and audio properties.
-   `manifest_service.py`: reads and writes processing history.
-   `incremental_service.py`: decides which versions are new.
-   `zip_service.py`: prepares and verifies the Azure-compatible
    archive.
-   `azure_speech_service.py`: Azure dataset submission and status
    checks.
-   `processing_worker.py`: coordinates the complete workflow.
-   `config.py`: loads configuration safely.
-   `tests/`: automated tests for critical behaviour.

------------------------------------------------------------------------

## 15. Configuration and dependencies

Likely Python dependencies include:

  -----------------------------------------------------------------------
  Package                             Purpose
  ----------------------------------- -----------------------------------
  `fastapi`                           API framework

  `uvicorn`                           Runs the FastAPI application

  `boto3`                             AWS S3 integration

  `python-dotenv`                     Local development environment
                                      variables, if approved

  `pydantic`                          Request and data validation;
                                      FastAPI uses it

  `httpx` or an approved Azure SDK    HTTP/API communication, depending
                                      on the selected Azure integration

  `pytest`                            Automated tests
  -----------------------------------------------------------------------

Additional packages should be added only when the confirmed audio
validation or Azure integration requires them.

The Python standard library already includes useful modules such as:

-   `zipfile` for ZIP creation.
-   `hashlib` for content fingerprints.
-   `json` for manifest serialization.
-   `logging` for application logs.
-   `pathlib` and `tempfile` for safe local file handling.

Do not install a package just because it might be useful. First
establish the exact implementation requirement.

### 15.1 Environment configuration

A local `.env` file may contain development configuration, for example:

``` text
AWS_REGION=your-aws-region
S3_BUCKET_NAME=your-bucket-name
S3_MAIN_PREFIX=your-main-folder/

AZURE_SPEECH_ENDPOINT=your-approved-endpoint
AZURE_SPEECH_REGION=your-region
AZURE_SPEECH_API_VERSION=your-verified-api-version
```

These are placeholder names. Do not put real secrets in the example
file.

AWS credentials should preferably be provided through the company's
approved AWS profile, role, or credential mechanism rather than
hardcoded in `.env`.

The actual configuration names and authentication method should follow
company standards.

------------------------------------------------------------------------

## 16. Testing strategy

Testing is essential because an incorrect audio/transcript mapping can
create misleading training data.

### 16.1 Unit tests

Test individual components independently:

-   Transcript parser reads the real format correctly.
-   Parser preserves punctuation and Unicode.
-   Duplicate transcript entries are detected.
-   Missing audio objects are detected.
-   Empty transcripts are rejected.
-   Fingerprints change when audio or transcript changes.
-   Unchanged successful pairs are skipped.
-   Failed pairs can be retried.
-   ZIP contains exactly the expected files and metadata.

### 16.2 Integration tests

Test interactions with controlled resources or test environments:

-   Read objects from a test S3 prefix.
-   Read and parse a representative transcript file.
-   Create the ZIP.
-   Submit a small dataset to an approved Azure test resource.
-   Check Azure processing status.
-   Write and read the processing manifest.

Do not use production customer recordings for development tests unless
explicitly authorized.

### 16.3 End-to-end test scenarios

  -----------------------------------------------------------------------
  Scenario                            Expected result
  ----------------------------------- -----------------------------------
  A date contains valid new pairs     New pairs are packaged and
                                      submitted

  The same date is processed again    Previously successful pairs are
  without changes                     skipped

  A new chunk is added to an already  Only the new pair is submitted
  processed date                      

  Transcript changes but audio        Changed pair is treated as a new
  filename remains the same           version

  Audio changes but filename remains  Changed pair is treated as a new
  the same                            version

  Transcript references a missing     Pair is reported invalid
  audio file                          

  Audio has no transcript mapping     Pair is reported according to the
                                      agreed rule

  Azure rejects the archive           Job fails; items are not marked
                                      successful

  Azure accepts submission but        Failure is recorded; retry follows
  processing later fails              safe rules

  API request is repeated while a job Duplicate job is prevented or
  is running                          safely reconciled

  Two users trigger the same batch    Lock/concurrency control prevents
                                      duplicate submission

  Worker restarts during processing   Job can be reconciled using
                                      persisted state and Azure
                                      identifiers
  -----------------------------------------------------------------------

### 16.4 Test data

Start with a small, approved sample containing:

-   A few audio chunks.
-   Their real transcript format.
-   At least one mixed-language transcript if representative.
-   A missing-audio example.
-   An empty-transcript example.
-   A duplicate mapping example.
-   A changed transcript example.

A small sample is enough to validate the pipeline before processing
large daily volumes.

------------------------------------------------------------------------

## 17. Deployment and environments

The company environment is expected to use Azure for application
deployment, but the exact target service and pipeline are not yet
confirmed.

Possible deployment approaches include an approved Azure App Service,
Azure Container Apps, or another company-standard hosting platform.

The deployment design should account for:

-   Network access to AWS S3 and Azure Speech.
-   Secure identity and secret management.
-   Temporary storage for ZIP preparation.
-   Job execution duration.
-   Background worker lifecycle.
-   Logging and monitoring.
-   Deployment configuration per environment.
-   Access restrictions.

### 17.1 Development, testing, and production

A typical progression is:

-   **Local development:** build and test using approved sample data.
-   **Development environment:** connect to non-production resources.
-   **UAT/test environment:** allow business users to validate expected
    behaviour.
-   **Production:** process approved real data under operational
    controls.

Do not point local development code at production customer data by
default.

### 17.2 CI/CD

If the company uses Azure DevOps or another CI/CD platform, a pipeline
may:

1.  Install dependencies.
2.  Run formatting/lint checks if required.
3.  Run automated tests.
4.  Build the application/package/container.
5.  Deploy to the approved environment.
6.  Run health checks.

The exact pipeline should follow the team's existing deployment
standards.

------------------------------------------------------------------------

## 18. Performance and scaling considerations

The first version should be simple, but it should avoid design choices
that make scaling difficult.

Consider:

-   Process audio files in controlled batches.
-   Avoid loading every audio file into RAM at once.
-   Limit parallel downloads and Azure submissions.
-   Respect Azure API throttling and request limits.
-   Use bounded retries.
-   Track progress per batch and per item.
-   Clean temporary files.
-   Avoid multiple workers processing the same batch.
-   Store job state outside the lifetime of one API process.
-   Use a queue or managed worker if volume or reliability needs grow.

The right design depends on daily call volume, chunk sizes, archive
limits, and how quickly the team expects processing to finish.

------------------------------------------------------------------------

## 19. Important design decisions to confirm

The following items are not yet confirmed and should be discussed with
the mentor or infrastructure team before final implementation.

### Source data and folder structure

1.  What is the exact S3 bucket and main-folder structure?
2.  Are corrected recordings arranged into date-wise folders?
3.  Is `transcript.txt` present inside every date folder, or is there
    one shared transcript file?
4.  What is the exact real transcript-file format?
5.  Does the date represent call date, correction date, upload date, or
    ready-for-processing date?
6.  Can corrected data be added to an older date after that date has
    already been processed?
7.  How does the upstream team indicate that all files for a date/batch
    are ready?
8.  Are audio chunks always WAV, or are other formats used?

### Azure requirements

9.  Which Azure Speech resource and region must be used?
10. Which Custom Speech API version is approved?
11. Which dataset type is required for the corrected audio and human
    transcripts?
12. What exact ZIP layout and metadata format does that API require?
13. Does the selected API accept direct file upload, or must the ZIP be
    hosted at a content URL?
14. Does each upload create a new dataset, or is there a supported way
    to add data to an existing dataset?
15. Is the assignment only dataset creation, or does it include model
    training, evaluation, and deployment?

### Processing and operations

16. Will a user manually select a date and click Process, or must the
    system run on a schedule?
17. Should valid pairs be submitted if some pairs in the batch are
    invalid?
18. How should the system handle corrected files whose content changes
    but whose filenames remain the same?
19. Can more than one user or worker process batches concurrently?
20. What is the expected daily number and total size of audio chunks?
21. What is the required retention policy for ZIP files, temporary
    audio, logs, and processing history?
22. Which Azure hosting, monitoring, and CI/CD services are approved by
    the company?

These are implementation dependencies, not reasons to stop learning or
designing. A small prototype can proceed with approved sample data while
the remaining decisions are confirmed.

------------------------------------------------------------------------

## 20. Recommended implementation phases

Build the project incrementally. Do not start by implementing every
production feature at once.

### Phase 1: Understand the real data

-   Obtain access to the approved S3 bucket/prefix.
-   Inspect the actual folder structure.
-   Download or safely inspect a sample transcript file.
-   Confirm how transcript records map to audio filenames.
-   Inspect sample audio properties.
-   Confirm how a batch is declared ready.

**Deliverable:** documented source-data structure and a working sample
parser specification.

### Phase 2: Build S3 discovery and reading

-   Configure AWS access using the approved method.
-   List objects under a selected date/batch prefix.
-   Read the transcript file.
-   Identify the referenced audio chunks.
-   Produce a structured list of pairs.

**Deliverable:** a script/service that discovers and reads the correct
pairs without uploading anything to Azure.

### Phase 3: Add validation

-   Validate transcript records.
-   Check that referenced audio exists.
-   Check file size and audio properties.
-   Detect duplicates and missing mappings.
-   Produce a validation report.

**Deliverable:** only valid, correctly mapped pairs move forward.

### Phase 4: Verify Azure's exact dataset format

-   Identify the correct Custom Speech dataset type.
-   Confirm the API version and supported request method.
-   Read the current official format requirements.
-   Prepare a tiny sample archive.
-   Validate it against the documented requirements.

**Deliverable:** a ZIP that conforms to the selected Azure API's
documented format.

### Phase 5: Integrate Azure dataset submission

-   Configure secure Azure authentication.
-   Submit the sample archive to a non-production/test resource.
-   Capture the returned dataset/operation identifier.
-   Poll and interpret processing status.
-   Handle success and failure.

**Deliverable:** a small end-to-end dataset submission in the approved
test environment.

### Phase 6: Add incremental processing

-   Design the S3 manifest.
-   Generate audio/transcript fingerprints.
-   Skip unchanged successful pairs.
-   Detect changed versions.
-   Track submitted, processing, successful, and failed states.
-   Add safe retry and concurrency handling appropriate to expected
    usage.

**Deliverable:** repeat processing does not resubmit unchanged
successful data.

### Phase 7: Expose the workflow through FastAPI

-   Add the date/batch processing endpoint.
-   Add job status endpoint.
-   Add health endpoint.
-   Move long-running work into a worker/background execution mechanism.
-   Return a useful processing report.

**Deliverable:** users can trigger and inspect processing through an
API.

### Phase 8: Production hardening

-   Add authentication and authorization.
-   Add secure secret handling.
-   Add structured logs and monitoring.
-   Add temporary-file cleanup and retention controls.
-   Add concurrency protection.
-   Test failure and restart scenarios.
-   Integrate with the company's CI/CD and deployment standards.

**Deliverable:** a controlled, supportable production workflow.

------------------------------------------------------------------------

## 21. What is in scope and what may be out of scope?

### Current understood scope

-   Read corrected split audio chunks from S3.
-   Read human-corrected transcript mappings.
-   Support date/batch-based discovery.
-   Validate the audio/transcript pairs.
-   Identify new or changed data.
-   Create the Azure-required ZIP package.
-   Submit the dataset to Azure Custom Speech.
-   Track Azure processing status.
-   Store processing history to prevent duplicates.
-   Provide an API and processing report.

### Not yet confirmed as in scope

-   Splitting original full call recordings.
-   Performing speech recognition on raw audio.
-   Automatically generating corrected transcripts.
-   Human transcription or annotation UI.
-   Automatically training a new Custom Speech model.
-   Model evaluation and approval.
-   Deploying or replacing a production speech model.
-   Updating the live voice chatbot/telephony application.
-   Building a full frontend dashboard.
-   Building a complex database or distributed orchestration platform.

Do not implement these additional capabilities unless the mentor
confirms that they are required.

------------------------------------------------------------------------

## 22. Key terms

  -----------------------------------------------------------------------
  Term                                Simple meaning in this project
  ----------------------------------- -----------------------------------
  STT                                 Speech-to-Text; converts speech
                                      audio into written text

  Custom Speech                       Azure capability for adapting
                                      speech recognition to a domain

  Audio chunk                         A smaller audio segment split from
                                      a full call

  Transcript                          Written words corresponding to an
                                      audio segment

  Ground truth                        The trusted, correct transcript
                                      used as the reference

  Dataset                             Collection of audio and transcript
                                      examples

  S3 bucket                           AWS object-storage container

  S3 prefix                           Folder-like path used to organize
                                      objects in a bucket

  FastAPI                             Python framework used to expose API
                                      endpoints

  Boto3                               AWS SDK for Python

  API                                 A defined way for software systems
                                      to communicate

  ZIP archive                         Compressed package containing files
                                      and metadata

  Manifest                            File that records processing
                                      history and status

  Fingerprint/hash                    Value used to detect whether
                                      content has changed

  Idempotency                         Repeating a request does not repeat
                                      already completed work

  Background worker                   Separate process that performs
                                      long-running jobs

  Polling                             Checking an operation's status
                                      repeatedly until it finishes

  Dataset ID                          Azure identifier for a created
                                      dataset

  Retry                               Attempting an operation again after
                                      a recoverable failure

  CI/CD                               Automated testing and deployment
                                      process

  UAT                                 User Acceptance Testing; business
                                      users validate the system

  Dev                                 Development environment

  Test                                Environment for technical or
                                      functional testing

  Prod                                Production environment used for
                                      live operations

  Secret management                   Secure storage and access of keys,
                                      passwords, and tokens
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 23. Final mental model

Think of the application as a controlled bridge between two systems:

-   **AWS S3** holds the corrected audio chunks and their human-written
    transcripts.
-   **The Python/FastAPI application** discovers, validates, tracks, and
    packages those examples.
-   **Azure Speech Custom Speech** receives the correctly formatted
    dataset and processes it.

The most important correctness rule is:

> Every audio chunk submitted to Azure must be paired with the exact
> human-corrected transcript belonging to that chunk.

The most important operational rule is:

> Do not mark data as successfully processed until Azure confirms that
> the dataset processing has completed successfully.

The most important duplicate-prevention rule is:

> Track the version of each audio/transcript pair, not only its
> filename, so unchanged data is skipped and corrected versions can be
> processed.

The most important scope rule is:

> Automate dataset preparation and ingestion first. Treat model
> training, evaluation, and production deployment as separate steps
> until they are explicitly included in the assignment.

------------------------------------------------------------------------

## 24. Immediate next actions

Before writing the full implementation, complete these tasks in order:

1.  Get the exact corrected-recordings S3 prefix and inspect its real
    structure.
2.  Obtain a representative `transcript.txt` and confirm its exact
    syntax.
3.  Confirm what the date folder represents and how a batch is marked
    ready.
4.  Confirm the audio formats and inspect a few approved sample files.
5.  Identify the exact Azure Speech resource, Custom Speech dataset
    type, API version, and upload method.
6.  Verify the official Azure ZIP structure and limits for that exact
    API.
7.  Build a small local parser and validator using sample data.
8.  Create and validate one small ZIP.
9.  Submit one test dataset to the approved Azure test resource.
10. Add the processing manifest and duplicate protection.
11. Wrap the workflow in FastAPI and add job tracking.
12. Complete security, monitoring, testing, and deployment according to
    company standards.

**Do not begin with the full production application.** First prove that
one real corrected audio/transcript pair can be read from S3, validated,
packaged in the documented Azure format, and successfully processed by
the approved Azure resource. Then expand the workflow to batches and
production operation.
