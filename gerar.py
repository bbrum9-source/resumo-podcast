"""Gera os episódios do podcast "Resumo político" a partir de resumos/AAAA-MM-DD.json.

Para cada resumo sem MP3 em docs/episodios/, pede o áudio ao Google Cloud
Text-to-Speech e depois refaz docs/feed.xml. Precisa da variável de ambiente
GOOGLE_TTS_KEY (chave de API do Google Cloud com a Text-to-Speech API ativada).
"""
import base64
import datetime as dt
import email.utils
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent
RESUMOS = RAIZ / "resumos"
DOCS = RAIZ / "docs"
EPIS = DOCS / "episodios"
BASE_URL = os.environ.get("BASE_URL", "https://bbrum9-source.github.io/resumo-podcast")
VOZES = [v for v in os.environ.get(
    "VOZES", "pt-BR-Chirp3-HD-Charon,pt-BR-Neural2-B,pt-BR-Wavenet-B").split(",") if v]
LIMITE_BYTES = 4500  # a API aceita até 5.000 bytes por pedido

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def data_extenso(iso):
    d = dt.date.fromisoformat(iso)
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def paragrafos(r, iso):
    """Mesma ordem de leitura do app: abertura, e para cada tópico o fato e as opiniões."""
    P = [f"Resumo político. Notícias de {data_extenso(iso)}."]
    for i, t in enumerate(r.get("topicos") or []):
        P.append(f"Tópico {i + 1}. {t.get('titulo', '')}. {t.get('fato', '')}")
        for o in t.get("opinioes") or []:
            P.append(f"{o.get('autor', '')}: {o.get('texto', '')}")
    P.append("Fim do resumo. Até amanhã.")
    return [p.strip() for p in P if p.strip()]


def partir(P):
    """Junta parágrafos em pedaços abaixo do limite da API, quebrando frases longas se preciso."""
    pedacos, atual = [], ""
    for p in P:
        partes = [p]
        if len(p.encode()) > LIMITE_BYTES:
            partes, buf = [], ""
            for frase in p.replace(". ", ".\n").split("\n"):
                if len((buf + " " + frase).encode()) > LIMITE_BYTES and buf:
                    partes.append(buf.strip())
                    buf = ""
                buf += " " + frase
            if buf.strip():
                partes.append(buf.strip())
        for q in partes:
            cand = (atual + "\n\n" + q) if atual else q
            if len(cand.encode()) > LIMITE_BYTES and atual:
                pedacos.append(atual)
                atual = q
            else:
                atual = cand
    if atual:
        pedacos.append(atual)
    return pedacos


def sintetizar(texto, chave, voz):
    corpo = json.dumps({
        "input": {"text": texto},
        "voice": {"languageCode": "pt-BR", "name": voz},
        "audioConfig": {"audioEncoding": "MP3"},
    }).encode()
    req = urllib.request.Request(
        "https://texttospeech.googleapis.com/v1/text:synthesize?key=" + chave,
        data=corpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return base64.b64decode(json.load(resp)["audioContent"])


def gerar_audio(r, iso, chave):
    pedacos = partir(paragrafos(r, iso))
    ultimo_erro = None
    for voz in VOZES:
        try:
            audio = b"".join(sintetizar(p, chave, voz) for p in pedacos)
            print(f"{iso}: {len(pedacos)} pedaço(s), voz {voz}, {len(audio)} bytes")
            return audio
        except urllib.error.HTTPError as e:
            ultimo_erro = f"{e.code} {e.read().decode(errors='replace')[:300]}"
            print(f"{iso}: voz {voz} falhou ({ultimo_erro}); tentando a próxima", file=sys.stderr)
    raise SystemExit(f"Não foi possível gerar o áudio de {iso}: {ultimo_erro}")


def descricao(r):
    linhas = []
    for i, t in enumerate(r.get("topicos") or []):
        linhas.append(f"{i + 1}. {t.get('titulo', '')}")
    links = [l for l in (r.get("ouvir") or []) if str(l.get("url", "")).startswith("https://")]
    if links:
        linhas.append("")
        linhas.append("Para ouvir e assistir:")
        linhas += [f"{l.get('rotulo', '')}: {l['url']}" for l in links]
    linhas.append("")
    linhas.append("Resumo com as opiniões atribuídas aos jornalistas citados.")
    return "\n".join(linhas)


def feed(resumos):
    itens = []
    for iso, r in sorted(resumos.items(), reverse=True):
        mp3 = EPIS / f"{iso}.mp3"
        if not mp3.exists():
            continue
        d = dt.date.fromisoformat(iso)
        # publicado às 7h do dia seguinte, horário de Brasília
        pub = dt.datetime(d.year, d.month, d.day, 10, 0, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
        url = f"{BASE_URL}/episodios/{iso}.mp3"
        titulo = f"Resumo de {data_extenso(iso)}"
        desc = descricao(r)
        itens.append(f"""    <item>
      <title>{escape(titulo)}</title>
      <description>{escape(desc)}</description>
      <itunes:summary>{escape(desc)}</itunes:summary>
      <enclosure url="{escape(url)}" length="{mp3.stat().st_size}" type="audio/mpeg"/>
      <guid isPermaLink="false">resumo-politico-{iso}</guid>
      <pubDate>{email.utils.format_datetime(pub)}</pubDate>
      <itunes:explicit>false</itunes:explicit>
    </item>""")
    agora = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Resumo político</title>
    <link>{BASE_URL}/</link>
    <language>pt-br</language>
    <description>Resumo diário da política brasileira, com as notícias do dia anterior e a opinião dos jornalistas. Uso particular.</description>
    <itunes:author>Resumo político</itunes:author>
    <itunes:image href="{BASE_URL}/capa.png"/>
    <itunes:category text="News"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
    <lastBuildDate>{agora}</lastBuildDate>
{chr(10).join(itens)}
  </channel>
</rss>
"""
    (DOCS / "feed.xml").write_text(xml, encoding="utf-8")
    print(f"feed.xml com {len(itens)} episódio(s)")


def main():
    EPIS.mkdir(parents=True, exist_ok=True)
    resumos = {}
    for f in sorted(RESUMOS.glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        iso = r.get("data") or f.stem
        resumos[iso] = r
    faltando = [iso for iso in resumos if not (EPIS / f"{iso}.mp3").exists()]
    if faltando:
        chave = os.environ.get("GOOGLE_TTS_KEY", "").strip()
        if not chave:
            raise SystemExit("Falta a chave GOOGLE_TTS_KEY (Settings > Secrets and variables > Actions).")
        for iso in sorted(faltando)[-7:]:  # no máximo os 7 mais recentes de uma vez
            (EPIS / f"{iso}.mp3").write_bytes(gerar_audio(resumos[iso], iso, chave))
    feed(resumos)


if __name__ == "__main__":
    main()
