"""Aplica em lote somente exceções que são cópias exatas na mesma obra."""

from pathlib import Path

from central_v2.backend.state.image_validation import (
    catalog, chapter_directories, image_hash, read_chapter, record_application,
)
from processamento.validacao_imagens.corretor_dimensoes import corrigir_imagem


def matching_pages(manga: Path, chapter: str, filename: str) -> list[dict]:
    rows = catalog(manga, "", "")["chapters"]
    reference = next((image for row in rows if row["chapter"] == chapter
                      for image in row["images"] if image["file"] == filename), None)
    owner = next((row for row in rows if row["chapter"] == chapter), None)
    if reference is None or owner is None:
        raise ValueError("A análise desta página expirou. Execute a validação novamente.")
    matches = [{"chapter": row["chapter"], "file": image["file"]}
               for row in rows for image in row["images"]
               if image["content_hash"] == reference["content_hash"]
               and row["dominant_width"] == owner["dominant_width"]
               and image["width"] == reference["width"]
               and image["height"] == reference["height"]]
    return matches


def validate_group(manga: Path, chapter: str, filename: str, targets: object) -> list[dict]:
    if not isinstance(targets, list) or len(targets) < 2 or any(
        not isinstance(target, dict) or set(target) != {"chapter", "file"}
        or not isinstance(target["chapter"], str) or not isinstance(target["file"], str)
        for target in targets
    ):
        raise ValueError("Seleção de páginas inválida.")
    expected = matching_pages(manga, chapter, filename)
    keys = [(target["chapter"], target["file"]) for target in targets]
    if len(set(keys)) != len(keys) or set(keys) != {
        (target["chapter"], target["file"]) for target in expected
    }:
        raise ValueError("O grupo mudou. Atualize a validação antes de aplicar.")
    directories = chapter_directories(manga)
    for target in expected:
        source = directories[target["chapter"]] / target["file"]
        backup = source.with_name(f"{source.stem}_old{source.suffix}")
        if backup.exists() or backup.is_symlink():
            raise ValueError(f"A correção foi bloqueada: {backup.name} já existe.")
    return expected


def apply_group(manga: Path, chapter: str, filename: str, targets: list[dict], progress) -> list[dict]:
    planned = validate_group(manga, chapter, filename, targets)
    reference = read_chapter(manga, chapter)["analysis"]
    image = next(item for item in reference["images"] if item["file"] == filename)
    expected_hash = image_hash(chapter_directories(manga)[chapter] / filename)
    target_width = reference["dominant_width"]
    results = []
    for index, target in enumerate(planned, 1):
        name, file = target["chapter"], target["file"]
        try:
            current = read_chapter(manga, name)
            entry = next((item for item in current["analysis"]["images"]
                          if item["file"] == file and item["classification"] == "EXCECAO_DIMENSAO"), None) if current else None
            if entry is None or current["analysis"]["dominant_width"] != target_width:
                raise ValueError("a análise mudou. Execute a validação novamente.")
            source = chapter_directories(manga)[name] / file
            if image_hash(source) != expected_hash or (entry["width"], entry["height"]) != (image["width"], image["height"]):
                raise ValueError("a imagem mudou. Execute a validação novamente.")
            result = corrigir_imagem(source, (entry["width"], entry["height"]), target_width)
            record_application(manga, name, file, float(current["analysis"]["tolerance_percent"]))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"{len(results)} de {len(planned)} página(s) aplicadas. Cap. {name}, {file}: {exc}") from exc
        results.append({"chapter": name, "status": "applied", **result})
        progress(name, {"completed": index, "total": len(planned),
                        "percent": round(index * 100 / len(planned)),
                        "message": f"Cap. {name}: {file} corrigida ({index}/{len(planned)})."})
    return results
