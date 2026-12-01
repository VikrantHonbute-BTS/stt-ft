"""Prototype: corrected-recordings S3 prefix -> ZIP -> S3 staging -> Azure Speech.

Before enabling processing, verify the transcript syntax and ZIP contract against
real approved data and current Azure documentation. This prototype deliberately
fails closed until both confirmations are explicitly configured.

Run with: uvicorn stt_data_aws_to_azure:app --port 8000
"""
import hashlib
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone

import boto3
import requests
from fastapi import BackgroundTasks, FastAPI, HTTPException

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger(__name__)
LINE = re.compile(r"^(?P<file>\S+?\.wav)[ \t]+(?P<text>.+)$", re.IGNORECASE)
TRANSCRIPT_FORMAT_CONFIRMED = os.getenv("TRANSCRIPT_FORMAT_CONFIRMED", "false").lower() == "true"
AZURE_DATASET_FORMAT_CONFIRMED = os.getenv("AZURE_DATASET_FORMAT_CONFIRMED", "false").lower() == "true"
jobs = {}
jobs_lock = threading.Lock()
active_job_id = None
active_job_lock = threading.Lock()


def settings():
    """Load settings on demand so the health/API process can start without secrets."""
    required = (
        "S3_BUCKET", "S3_CORRECTED_PREFIX", "AZURE_SPEECH_KEY",
        "AZURE_PROJECT_ID", "AZURE_SPEECH_API_VERSION",
    )
    missing = [key for key in required if not os.getenv(key)]
    if not os.getenv("AZURE_SPEECH_ENDPOINT") and not os.getenv("AZURE_SPEECH_REGION"):
        missing.append("AZURE_SPEECH_ENDPOINT or AZURE_SPEECH_REGION")
    if missing:
        raise ValueError("Missing required configuration: " + ", ".join(missing))
    corrected_prefix = os.environ["S3_CORRECTED_PREFIX"].strip("/") + "/"
    staging_prefix = os.getenv("S3_STAGING_PREFIX", "stt-batches/").strip("/") + "/"
    if len(corrected_prefix.strip("/").split("/")) < 2:
        raise ValueError("S3_CORRECTED_PREFIX must target a child folder, not the bucket root or main folder")
    if corrected_prefix.startswith(staging_prefix) or staging_prefix.startswith(corrected_prefix):
        raise ValueError("S3_STAGING_PREFIX and S3_CORRECTED_PREFIX must not overlap")
    return {
        "bucket": os.environ["S3_BUCKET"],
        "corrected_prefix": corrected_prefix,
        "transcript_filename": os.getenv("TRANSCRIPT_FILE_NAME", "").strip(),
        "staging": staging_prefix,
        "key": os.environ["AZURE_SPEECH_KEY"],
        "project_id": os.environ["AZURE_PROJECT_ID"],
        "locale": os.getenv("LOCALE", "en-IN"),
        "api": (os.getenv("AZURE_SPEECH_ENDPOINT") or
                f"https://{os.environ['AZURE_SPEECH_REGION']}.api.cognitive.microsoft.com").rstrip("/")
               + f"/speechtotext/{os.environ['AZURE_SPEECH_API_VERSION']}",
        "poll_interval": max(1, int(os.getenv("AZURE_POLL_INTERVAL_SECONDS", "30"))),
        "poll_timeout": max(60, int(os.getenv("AZURE_POLL_TIMEOUT_SECONDS", "10800"))),
    }


def get_s3():
    return boto3.client("s3")


def update_job(job_id, **values):
    with jobs_lock:
        jobs[job_id].update(values)


def list_objects(client, cfg, prefix):
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=cfg["bucket"], Prefix=prefix):
        yield from page.get("Contents", [])


def build_zip(client, cfg, zip_path: str):
    """Package the complete corrected folder, rejecting ambiguous or invalid pairs."""
    lines, errors = [], []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        prefix = cfg["corrected_prefix"]
        objects = [obj for obj in list_objects(client, cfg, prefix) if not obj["Key"].endswith("/")]
        nested = [obj["Key"] for obj in objects
              if obj["Key"].startswith(prefix) and "/" in obj["Key"][len(prefix):]]
        if nested:
            errors.append(f"Corrected folder must contain files directly, not nested objects (example: {nested[0]})")
        direct = [obj for obj in objects if obj["Key"].startswith(prefix) and "/" not in obj["Key"][len(prefix):]]
        transcript_objects = [obj for obj in direct if obj["Key"].lower().endswith(".txt")]
        expected_transcript = cfg["transcript_filename"]
        if expected_transcript:
            transcript_objects = [obj for obj in transcript_objects
                                  if obj["Key"][len(prefix):] == expected_transcript]
            if len(transcript_objects) != 1:
                errors.append(f"Expected transcript file {expected_transcript!r} in the corrected folder")
        elif len(transcript_objects) != 1:
            errors.append(f"Expected exactly one transcript .txt file; found {len(transcript_objects)}")

        audio_objects = [obj for obj in direct if obj["Key"].lower().endswith(".wav")]
        if not audio_objects:
            errors.append("No WAV audio chunks were found directly in the corrected folder")
        names = {}
        for obj in audio_objects:
            filename = obj["Key"][len(prefix):]
            if filename in names:
                errors.append(f"Duplicate audio filename {filename!r}")
            names[filename] = obj
            if obj.get("Size", 0) <= 0:
                errors.append(f"Audio file is empty: {filename}")

        texts = {}
        if len(transcript_objects) == 1:
            body = client.get_object(Bucket=cfg["bucket"], Key=transcript_objects[0]["Key"])["Body"]
            try:
                raw = body.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                errors.append("Transcript file is not valid UTF-8")
                raw = ""
            finally:
                body.close()

            for line_number, raw_line in enumerate(raw.splitlines(), start=1):
                if not raw_line.strip():
                    continue
                match = LINE.fullmatch(raw_line.strip())
                if not match:
                    errors.append(f"Unrecognized transcript record on line {line_number}")
                    continue
                filename = match.group("file")
                text = match.group("text").strip()
                if not text:
                    errors.append(f"Empty transcript on line {line_number}")
                    continue
                if filename in texts:
                    errors.append(f"Duplicate transcript mapping for {filename!r}")
                    continue
                texts[filename] = text

        for filename in sorted(texts.keys() - names.keys()):
            errors.append(f"Transcript references missing audio {filename!r}")
        for filename in sorted(names.keys() - texts.keys()):
            errors.append(f"Audio has no transcript mapping: {filename!r}")

        if errors:
            raise ValueError("Corrected-folder validation failed: " + "; ".join(errors[:50]))

        for filename in sorted(names):
            obj = names[filename]
            member = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            member.compress_type = zipfile.ZIP_DEFLATED
            source = client.get_object(Bucket=cfg["bucket"], Key=obj["Key"])["Body"]
            try:
                with archive.open(member, "w", force_zip64=True) as target:
                    shutil.copyfileobj(source, target)
            finally:
                source.close()
            lines.append(f"{filename}\t{texts[filename]}")

        member = zipfile.ZipInfo("trans.txt", date_time=(1980, 1, 1, 0, 0, 0))
        member.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(member, ("\ufeff" + "\n".join(lines) + "\n").encode("utf-8"))
    return len(lines)


def azure_request(cfg, method, url, **kwargs):
    headers = {"Ocp-Apim-Subscription-Key": cfg["key"]}
    if "json" in kwargs:
        headers["Content-Type"] = "application/json"
    # Never automatically retry dataset creation: a timeout may follow a successful POST.
    attempts = 5 if method.upper() == "GET" else 1
    for attempt in range(attempts):
        response = requests.request(method, url, headers=headers, timeout=60, **kwargs)
        if response.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
            time.sleep(2 ** attempt * 2)
            continue
        response.raise_for_status()
        return response


def dataset_exists(cfg, name):
    url = f"{cfg['api']}/datasets"
    params = {"filter": f"displayName eq '{name}'"}
    while url:
        response = azure_request(cfg, "GET", url, params=params).json()
        if any(value.get("displayName") == name for value in response.get("values", [])):
            return True
        url = response.get("nextLink")
        params = None
    return False


def run(job_id, force):
    workdir, staged_key, dataset_created, terminal = tempfile.mkdtemp(), None, False, False
    cfg, client = None, None
    try:
        cfg = settings()
        client = get_s3()
        if not TRANSCRIPT_FORMAT_CONFIRMED or not AZURE_DATASET_FORMAT_CONFIRMED:
            raise ValueError("Confirm the transcript syntax and Azure ZIP/API contract before processing")
        update_job(job_id, status="zipping")
        zip_path = os.path.join(workdir, "dataset.zip")
        count = build_zip(client, cfg, zip_path)
        update_job(job_id, chunks=count)
        if count == 0:
            update_job(job_id, status="nothing_to_send")
            return

        digest = hashlib.sha256()
        with open(zip_path, "rb") as archive_file:
            for chunk in iter(lambda: archive_file.read(1024 * 1024), b""):
                digest.update(chunk)
        source_id = hashlib.sha256(cfg["corrected_prefix"].encode("utf-8")).hexdigest()[:8]
        name = f"stt_{source_id}_{digest.hexdigest()[:12]}"
        if not force and dataset_exists(cfg, name):
            update_job(job_id, status="skipped", dataset_name=name,
                       detail="identical archive already exists in Azure")
            return
        if force:
            name += "_" + uuid.uuid4().hex[:6]
        update_job(job_id, dataset_name=name, status="uploading")

        staged_key = f"{cfg['staging']}{name}.zip"
        client.upload_file(zip_path, cfg["bucket"], staged_key)
        content_url = client.generate_presigned_url(
            "get_object", Params={"Bucket": cfg["bucket"], "Key": staged_key}, ExpiresIn=6 * 3600
        )
        body = {
            "kind": "Acoustic",
            "displayName": name,
            "description": f"Automated dataset created {datetime.now(timezone.utc).isoformat()}",
            "project": {"self": f"{cfg['api']}/projects/{cfg['project_id']}"},
            "contentUrl": content_url,
            "locale": cfg["locale"],
        }
        update_job(job_id, status="creating_dataset")
        response = azure_request(cfg, "POST", f"{cfg['api']}/datasets", json=body).json()
        dataset_url = response.get("self")
        if not dataset_url:
            raise ValueError("Azure response did not include a dataset URL")
        dataset_created = True
        update_job(job_id, status="azure_processing", dataset_url=dataset_url)

        deadline = time.monotonic() + cfg["poll_timeout"]
        while time.monotonic() < deadline:
            dataset = azure_request(cfg, "GET", dataset_url).json()
            status = dataset.get("status", "").lower()
            if status in {"succeeded", "failed", "canceled", "cancelled"}:
                terminal = True
                properties = dataset.get("properties", {})
                success = status == "succeeded"
                update_job(job_id, status="done" if success else "failed",
                           accepted_lines=properties.get("acceptedLineCount"),
                           rejected_lines=properties.get("rejectedLineCount"),
                           detail=None if success else f"Azure dataset status: {dataset.get('status')}")
                return
            time.sleep(cfg["poll_interval"])
        update_job(job_id, status="timed_out", detail="Azure processing did not reach a terminal state in time")
    except Exception as error:
        logger.error("Dataset job %s failed (%s)", job_id, type(error).__name__)
        detail = str(error)[:300] if isinstance(error, ValueError) else (
            f"Processing failed ({type(error).__name__}); check server logs"
        )
        update_job(job_id, status="failed", detail=detail)
    finally:
        # If Azure may still be fetching the archive, retain it for manual reconciliation.
        if client and cfg and staged_key and (not dataset_created or terminal):
            try:
                client.delete_object(Bucket=cfg["bucket"], Key=staged_key)
            except Exception:
                logger.warning("Could not remove staging object for job %s", job_id)
        shutil.rmtree(workdir, ignore_errors=True)


app = FastAPI(title="Custom STT dataset automation")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/datasets", status_code=202)
def start(bg: BackgroundTasks, force: bool = False):
    global active_job_id
    try:
        cfg = settings()
    except ValueError as error:
        raise HTTPException(503, str(error)) from error
    if not TRANSCRIPT_FORMAT_CONFIRMED or not AZURE_DATASET_FORMAT_CONFIRMED:
        raise HTTPException(503, "Confirm the transcript syntax and Azure ZIP/API contract before processing")
    job_id = uuid.uuid4().hex
    with active_job_lock:
        if active_job_id is not None:
            raise HTTPException(409, "A corrected-folder dataset job is already processing")
        active_job_id = job_id
    with jobs_lock:
        jobs[job_id] = {"status": "queued", "source_prefix": cfg["corrected_prefix"]}

    def task():
        global active_job_id
        try:
            run(job_id, force)
        finally:
            with active_job_lock:
                if active_job_id == job_id:
                    active_job_id = None

    bg.add_task(task)
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def job(job_id: str):
    with jobs_lock:
        result = jobs.get(job_id)
        if result is None:
            raise HTTPException(404, "unknown job")
        return result.copy()