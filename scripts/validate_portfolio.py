from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "index.html", ROOT / "portfolio-3periodo" / "index.html"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
EXPECTED_PROJECTS = {
    "analisador-dados-financeiros",
    "Loja-SQL",
    "help-desk-api",
}
STALE_MARKERS = [
    "18 projetos",
    "sistema-estoque-api",
    "sistema-login-api",
    "sistema-agendamento-api",
    "dashboard-vendas",
    "sistema-gestao-vagas-",
    "wa.me/",
    "backend principal",
]


class PortfolioParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.ids = set()
        self.duplicates = []
        self.hrefs = []
        self.errors = []
        self.lang = None
        self.title_seen = False
        self.description_seen = False
        self.h1_count = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang")
        if tag == "title":
            self.title_seen = True
        if tag == "h1":
            self.h1_count += 1
        if tag == "meta" and attrs.get("name", "").lower() == "description" and attrs.get("content"):
            self.description_seen = True
        element_id = attrs.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicates.append(element_id)
            self.ids.add(element_id)
        if tag == "a" and attrs.get("href"):
            self.hrefs.append((attrs["href"], attrs.get("target"), attrs.get("rel", "")))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack:
            self.errors.append(f"fechamento inesperado </{tag}>")
            return
        if self.stack[-1] != tag:
            self.errors.append(f"esperado </{self.stack[-1]}> antes de </{tag}>")
            if tag in self.stack:
                while self.stack and self.stack[-1] != tag:
                    self.stack.pop()
                if self.stack:
                    self.stack.pop()
            return
        self.stack.pop()


def validate_page(page):
    errors = []
    relative = page.relative_to(ROOT)
    source = page.read_text(encoding="utf-8")
    if not source.lstrip().lower().startswith("<!doctype html>"):
        errors.append("doctype HTML5 ausente")
    parser = PortfolioParser()
    try:
        parser.feed(source)
        parser.close()
    except Exception as exc:
        errors.append(f"falha ao analisar HTML: {exc}")
    if parser.lang != "pt-BR":
        errors.append("atributo lang deve ser pt-BR")
    if not parser.title_seen:
        errors.append("title ausente")
    if not parser.description_seen:
        errors.append("meta description ausente")
    if parser.h1_count != 1:
        errors.append(f"esperado exatamente um h1; encontrados {parser.h1_count}")
    if parser.duplicates:
        errors.append("IDs duplicados: " + ", ".join(parser.duplicates))
    if parser.stack:
        errors.append("tags sem fechamento: " + ", ".join(parser.stack))
    if parser.errors:
        errors.extend(parser.errors)

    for href, target, rel in parser.hrefs:
        parts = urlsplit(href)
        if href.startswith("#"):
            anchor = unquote(parts.fragment)
            if anchor and anchor not in parser.ids:
                errors.append(f"âncora inexistente: {href}")
        elif parts.scheme in {"http", "https", "mailto"} or href.startswith("tel:"):
            if target == "_blank":
                rel_tokens = set(rel.lower().split())
                if not {"noopener", "noreferrer"}.issubset(rel_tokens):
                    errors.append(f"link _blank sem noopener/noreferrer: {href}")
        elif parts.scheme:
            errors.append(f"esquema de link não permitido: {href}")
        else:
            local_path = unquote(parts.path)
            if not local_path:
                continue
            destination = (page.parent / local_path).resolve()
            if not destination.is_relative_to(ROOT) or not destination.exists():
                errors.append(f"arquivo local inexistente ou fora do projeto: {href}")
            elif parts.fragment and destination.suffix.lower() == ".html":
                target_source = destination.read_text(encoding="utf-8")
                target_parser = PortfolioParser()
                target_parser.feed(target_source)
                if unquote(parts.fragment) not in target_parser.ids:
                    errors.append(f"âncora local inexistente: {href}")

    if relative == Path("index.html"):
        for project in EXPECTED_PROJECTS:
            if project not in source:
                errors.append(f"link do projeto principal ausente: {project}")
        if "portfolio-3periodo/index.html" not in source:
            errors.append("link para a página técnica ausente")
    if relative == Path("portfolio-3periodo/index.html"):
        for project in EXPECTED_PROJECTS:
            if project not in source:
                errors.append(f"estudo de caso ausente: {project}")
        lowered = source.lower()
        for marker in STALE_MARKERS:
            if marker.lower() in lowered:
                errors.append(f"conteúdo desatualizado encontrado: {marker}")

    if errors:
        print(f"ERRO {relative}:")
        for error in errors:
            print(f"  - {error}")
        return False
    print(f"OK   {relative}")
    return True


def main():
    success = all(page.exists() for page in PAGES)
    if not success:
        print("ERRO: uma ou mais páginas esperadas não existem.")
        return 1
    results = [validate_page(page) for page in PAGES]
    css = ROOT / "styles.css"
    if not css.exists():
        print("ERRO: styles.css não encontrado.")
        results.append(False)
    else:
        print("OK   styles.css")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
