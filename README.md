# Resumo político — podcast particular

Todo dia a tarefa agendada salva o resumo em `resumos/AAAA-MM-DD.json`. A automação do GitHub (`.github/workflows/podcast.yml`) roda `gerar.py`, que cria o MP3 com o Google Cloud Text-to-Speech em `docs/episodios/` e atualiza `docs/feed.xml`.

- Feed: https://bbrum9-source.github.io/resumo-podcast/feed.xml
- Chave do Google: segredo `GOOGLE_TTS_KEY` em Settings > Secrets and variables > Actions.
- Para gerar de novo à mão: aba Actions > "Gerar podcast" > Run workflow.
