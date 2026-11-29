"""Offline PDF extraction contract and source page numbering."""

from base64 import b64encode
from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from studio.tests.api_test_case import StudioApiTestCase


def sample_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    page = writer.add_blank_page(200, 200)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    )
                }
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 14 Tf 20 120 Td (Synthetic warranty policy) Tj ET")
    page[NameObject("/Contents")] = stream
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class PdfImportApiTests(StudioApiTestCase):
    async def test_preview_preserves_original_page_number_without_saving(self):
        path = "/api/v1/knowledge/pdf-preview"
        body = {"content": b64encode(sample_pdf()).decode("ascii")}
        self.assertEqual((await self.client.post(path, json=body)).status_code, 403)
        headers = await self.headers()
        response = await self.client.post(path, headers=headers, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json(),
            {"page_count": 2, "pages": [{"page": 2, "text": "Synthetic warranty policy"}]},
        )
        self.assertFalse((self.root / ".agent-state").exists())
        for invalid in ("not encoded", b64encode(b"%PDF-invalid").decode("ascii")):
            failure = await self.client.post(path, headers=headers, json={"content": invalid})
            self.assertEqual(failure.status_code, 422)
