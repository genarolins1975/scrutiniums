#!/bin/bash
# Dois cliques no Finder abrem o Terminal e rodam a coleta nesta pasta.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 não encontrado. Instale em https://www.python.org/downloads/ e rode de novo."
  read -r -p "Tecle Enter para fechar." _
  exit 1
fi
python3 coletar.py "$@"
echo
read -r -p "Tecle Enter para fechar." _
