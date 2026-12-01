import io
import os
import tempfile
import unittest
import zipfile
from unittest.mock import Mock

import stt_data_aws_to_azure as pipeline


class BuildZipTests(unittest.TestCase):
    def setUp(self):
        self.prefix = "main/corrected/"
        self.cfg = {
            "bucket": "unit-test-bucket",
            "corrected_prefix": self.prefix,
            "transcript_filename": "transcript.txt",
        }
        self.audio = b"mock wav bytes"
        self.transcript = "chunk_01.wav Hello, नमस्ते!\n".encode("utf-8")
        self.client = Mock()
        self.paginator = self.client.get_paginator.return_value
        self.paginator.paginate.return_value = [{"Contents": [
            {"Key": f"{self.prefix}chunk_01.wav", "Size": len(self.audio)},
            {"Key": f"{self.prefix}transcript.txt", "Size": len(self.transcript)},
            {"Key": "main/original/full_call.wav", "Size": 100},
        ]}]

        def get_object(Bucket, Key):
            content = self.transcript if Key.endswith(".txt") else self.audio
            return {"Body": io.BytesIO(content)}

        self.client.get_object.side_effect = get_object

    def test_builds_dataset_from_only_corrected_prefix_and_preserves_unicode(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            archive_path = os.path.join(temp_dir, "dataset.zip")
            count = pipeline.build_zip(self.client, self.cfg, archive_path)

            self.assertEqual(count, 1)
            self.paginator.paginate.assert_called_once_with(
                Bucket=self.cfg["bucket"], Prefix=self.prefix
            )
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(set(archive.namelist()), {"chunk_01.wav", "trans.txt"})
                self.assertEqual(archive.read("chunk_01.wav"), self.audio)
                transcript = archive.read("trans.txt").decode("utf-8-sig")
                self.assertEqual(transcript, "chunk_01.wav\tHello, नमस्ते!\n")

    def test_rejects_nested_objects_instead_of_silently_ignoring_them(self):
        self.paginator.paginate.return_value = [{"Contents": [
            {"Key": f"{self.prefix}nested/chunk_01.wav", "Size": len(self.audio)},
            {"Key": f"{self.prefix}transcript.txt", "Size": len(self.transcript)},
        ]}]

        with tempfile.TemporaryDirectory() as temp_dir:
            archive_path = os.path.join(temp_dir, "dataset.zip")
            with self.assertRaisesRegex(ValueError, "not nested objects"):
                pipeline.build_zip(self.client, self.cfg, archive_path)

    def test_rejects_missing_audio_references(self):
        self.transcript = b"not_in_folder.wav Some transcript\n"
        self.paginator.paginate.return_value = [{"Contents": [
            {"Key": f"{self.prefix}transcript.txt", "Size": len(self.transcript)},
        ]}]

        with tempfile.TemporaryDirectory() as temp_dir:
            archive_path = os.path.join(temp_dir, "dataset.zip")
            with self.assertRaisesRegex(ValueError, "references missing audio"):
                pipeline.build_zip(self.client, self.cfg, archive_path)


if __name__ == "__main__":
    unittest.main()
