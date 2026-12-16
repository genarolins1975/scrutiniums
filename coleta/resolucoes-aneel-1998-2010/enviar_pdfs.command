#!/bin/bash
# Dois cliques no Finder: confere os PDFs da pasta pdf e envia ao GitHub (branch temporário).
cd "$(dirname "$0")" || exit 1
python3 enviar_pdfs.py "$@"
echo
read -r -p "Tecle Enter para fechar." _
