import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from party_member.api import create_app
from party_member.character import load_character
from party_member.config import RuntimeSettings
from party_member.events import EventBus
from party_member.importer import draft_to_files, read_sheet, save_character, slugify
from party_member.llm.base import LLMError
from party_member.llm.ollama_provider import OllamaProvider
from party_member.session import SessionManager

DRAFT = {
    "name": "Lyra Vento-Norte",
    "wake_words": ["Lyra"],
    "rules_system": "Tormenta20",
    "identity": [{"field": "raça", "value": "Elfa"}, {"field": "classe", "value": "Barda"}],
    "attributes": [{"field": "carisma", "value": "4"}],
    "combat": [{"field": "pontos de vida", "value": "22"}],
    "inventory": ["Alaúde"],
    "abilities": ["Inspiração"],
    "relationships": [],
    "other": [],
    "personality": "- Curiosa e falante.",
    "background": "Cresceu num porto.",
    "memories": [{"title": "O naufrágio", "content": "Sobrevivi a um naufrágio."}],
    "missing": ["idade"],
}

FORM_PDF = b"""%PDF-1.6
1 0 obj<</Type/Catalog/Pages 2 0 R/AcroForm<</Fields[4 0 R]>>>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Annots[4 0 R]>>endobj
4 0 obj<</Type/Annot/Subtype/Widget/FT/Tx/T(CharacterName)/V(Lyra)/Rect[0 0 100 20]>>endobj
trailer<</Root 1 0 R>>
startxref
0
%%EOF"""


def test_reads_office_files_and_fillable_pdf():
    from docx import Document
    from openpyxl import Workbook

    document, buffer = Document(), io.BytesIO()
    document.add_paragraph("Nome: Lyra")
    document.add_table(rows=1, cols=2).rows[0].cells[0].text = "Carisma"
    document.save(buffer)
    assert "Carisma" in read_sheet("ficha.docx", buffer.getvalue(), False).text

    book, buffer = Workbook(), io.BytesIO()
    book.active.append(["Força", 12])
    book.save(buffer)
    assert "Força | 12" in read_sheet("ficha.xlsx", buffer.getvalue(), False).text

    pdf = read_sheet("ficha.pdf", FORM_PDF, True)
    assert "CharacterName: Lyra" in pdf.text
    assert pdf.attachments[0].media_type == "application/pdf"
    with pytest.raises(ValueError, match="escaneado"):
        read_sheet("ficha.pdf", FORM_PDF, False)


def test_photos_are_converted_to_jpeg_and_bad_files_rejected():
    buffer = io.BytesIO()
    Image.new("RGB", (4000, 3000), "white").save(buffer, "PNG")
    photo = read_sheet("ficha.png", buffer.getvalue(), False).attachments[0]
    assert photo.media_type == "image/jpeg"
    assert max(Image.open(io.BytesIO(photo.data)).size) == 2200
    for name, data in (("a.exe", b"x"), ("a.png", b"nao e imagem"), ("a.txt", b"")):
        with pytest.raises(ValueError):
            read_sheet(name, data, True)


def test_draft_becomes_a_loadable_character(env):
    name, files, missing = draft_to_files(json.dumps(DRAFT))
    slug, replaced = save_character(env.characters_dir, files, env.data_dir / "backups")
    assert (slug, replaced, missing) == ("lyra-vento-norte", False, ["idade"])
    lyra = load_character(env.characters_dir, slug)
    assert lyra.name == name and lyra.wake_words == ["Lyra"] and lyra.rules == "Tormenta20"
    assert lyra.sheet["raça"] == "Elfa" and lyra.sheet["inventory"] == ["Alaúde"]
    assert lyra.seed_memories[0]["title"] == "O naufrágio"
    with pytest.raises(FileExistsError):
        save_character(env.characters_dir, files, env.data_dir / "backups")
    assert save_character(env.characters_dir, files, env.data_dir / "backups", True)[1]
    assert len(list((env.data_dir / "backups").iterdir())) == 1


def test_placeholders_and_code_fences_from_small_models_are_removed():
    messy = DRAFT | {
        "identity": [{"field": "idade", "value": "missing"}, {"field": "classe", "value": "Barda"}],
        "personality": "```markdown\n**Traços:** curiosa\n```",
        "background": "Não informado",
    }
    _, files, _ = draft_to_files(json.dumps(messy))
    assert "idade" not in files["character.yaml"] and "classe: Barda" in files["character.yaml"]
    assert files["personality.md"] == "**Traços:** curiosa"
    assert files["background.md"] == ""


def test_unsafe_or_broken_files_are_not_saved(env):
    backups = env.data_dir / "backups"
    for files in (
        {"character.yaml": "name: X", "../fora.md": "x"},
        {"character.yaml": "name: [sem fim"},
        {"character.yaml": "race: Elfa"},
        {
            "character.yaml": "name: X",
            "memories/inicio.yaml": "- title: a\n  seed: true\n  content: b",
        },
    ):
        with pytest.raises(ValueError):
            save_character(env.characters_dir, files, backups)
    assert slugify("../../Étc") == "etc"
    assert not (env.characters_dir / "x").exists()


async def test_images_go_to_claude_even_when_chatting_with_a_local_model(env, store, provider):
    claude = type(provider)(json.dumps(DRAFT))
    claude.supports_pdf = True
    runtime = RuntimeSettings(tts_engine="none", llm_provider="ollama")
    manager = SessionManager(
        env,
        runtime,
        store,
        EventBus(),
        provider_factory=lambda e, r: (
            claude if r.llm_provider in ("anthropic", "claude-code") else provider
        ),
    )
    buffer = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(buffer, "PNG")

    await manager.import_sheet("ficha.png", buffer.getvalue())
    assert len(claude.calls) == 1 and provider.calls == []

    provider.text = json.dumps(DRAFT)
    await manager.import_sheet("ficha.txt", b"Nome: Lyra")  # texto fica no modelo local
    assert len(claude.calls) == 1 and len(provider.calls) == 1


async def test_ollama_provider_refuses_attachments():
    from party_member.llm.base import Attachment

    with pytest.raises(LLMError, match="Claude"):
        await OllamaProvider("qwen3:14b", client=object()).generate_response(
            "s", "u", 100, attachments=[Attachment("image/jpeg", b"x")]
        )


def test_import_review_save_and_use(env, store, provider):
    provider.text = json.dumps(DRAFT)
    runtime = RuntimeSettings(tts_engine="none", wake_words=["Thorin"])
    manager = SessionManager(
        env, runtime, store, EventBus(), provider_factory=lambda e, r: provider
    )
    with TestClient(create_app(env, manager), base_url="http://127.0.0.1") as client:
        draft = client.post(
            "/api/character/import?filename=ficha.txt", content=b"Nome: Lyra"
        ).json()
        assert "Nome: Lyra" in provider.calls[0][1]
        assert not (env.characters_dir / "lyra-vento-norte").exists()  # so apos a revisao
        assert client.get("/api/usage").json()["interactions"] == 0

        saved = client.post("/api/characters", json={"files": draft["files"]}).json()
        assert saved == {"character": "lyra-vento-norte", "activated": True}
        assert client.get("/api/character").json()["name"] == "Lyra Vento-Norte"
        assert manager.detector.wake_words == ["Lyra"]
        assert client.get("/api/memories").json()[0]["title"] == "O naufrágio"

        changed = dict(draft["files"])
        changed["memories/inicio.yaml"] = "- title: Nova\n  content: Outra lembrança\n"
        assert client.post("/api/characters", json={"files": changed}).status_code == 409
        client.post("/api/characters", json={"files": changed, "overwrite": True})
        assert [m["title"] for m in client.get("/api/memories").json()] == ["Nova"]

        evil = {"origin": "https://site-malicioso.example"}
        url = "/api/character/import?filename=a.txt"
        assert client.post(url, content=b"x", headers=evil).status_code == 403


def test_slugify_avoids_windows_reserved_names():
    from party_member.importer import slugify

    for reserved in ("Con", "PRN", "Aux", "nul", "COM1", "com9", "LPT1", "lpt9"):
        result = slugify(reserved)
        assert result == f"{reserved.lower()}-personagem"
