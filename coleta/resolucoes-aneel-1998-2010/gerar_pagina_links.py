#!/usr/bin/env python3
"""Gera baixar_manual.html: a lista dos 1.095 atos tarifários (pedido_lai/atos_tarifarios_aneel_1998_2010.csv)
como links para o CEDOC, agrupados por ano, para download manual no Safari (abrir o PDF e salvar com Command + S).

O site da ANEEL bloqueia acesso por programa; o download é feito pela pessoa, link a link. A página guarda no
navegador quais links já foram clicados. Uso: python3 gerar_pagina_links.py
"""
from __future__ import annotations

import csv
import html
import json
import os
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
LISTA = os.path.join(AQUI, "pedido_lai", "atos_tarifarios_aneel_1998_2010.csv")
SAIDA = os.path.join(AQUI, "baixar_manual.html")
CEDOC = "https://www2.aneel.gov.br/cedoc/"
ETAPAS = (("Etapa 1", "2004 a 2010", range(2010, 2003, -1)), ("Etapa 2", "1998 a 2003", range(2003, 1997, -1)))


def main() -> None:
    with open(LISTA, encoding="utf-8-sig") as f:
        atos = list(csv.DictReader(f, delimiter=";"))
    por_ano = defaultdict(list)
    for a in atos:
        por_ano[int(a["ano"])].append(a)

    secoes = []
    for etapa, periodo, anos in ETAPAS:
        n_etapa = sum(len(por_ano[a]) for a in anos)
        blocos = []
        for ano in anos:
            linhas = []
            for a in sorted(por_ano[ano], key=lambda x: int(x["numero"])):
                arq = a["arquivo_cedoc_presumido"]
                sigla = "REH" if a["tipo_ato"].startswith("Resolução Homologatória") else "RES"
                dist = html.escape(a["distribuidora_segundo_a_ementa"] or "distribuidora não identificada na ementa")
                linhas.append(
                    f'<li data-arq="{arq}"><label><input type="checkbox" aria-label="{arq} baixado"></label>'
                    f'<a href="{CEDOC}{arq}" target="_blank" rel="noopener">{sigla} {int(a["numero"])}/{ano}</a>'
                    f'<span class="data">{a["data"][8:10]}/{a["data"][5:7]}</span><span class="dist">{dist}</span></li>')
            blocos.append(
                f'<details class="ano" data-ano="{ano}"><summary><span class="t">{ano}</span>'
                f'<span class="prog" data-prog="{ano}">0 de {len(por_ano[ano])}</span></summary>'
                f'<ol>{"".join(linhas)}</ol></details>')
        secoes.append(f'<section><h2>{etapa}: {periodo} <small>{n_etapa} atos</small></h2>{"".join(blocos)}</section>')

    pagina = MODELO.replace("{{SECOES}}", "".join(secoes)).replace("{{TOTAL}}", f"{len(atos):,}".replace(",", "."))
    pagina = pagina.replace("{{ANOS}}", json.dumps(sorted(por_ano)))
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write(pagina)
    print(f"{SAIDA}: {len(atos)} atos")


MODELO = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Resoluções ANEEL 1998 a 2010</title>
<style>
:root{--fundo:#f7f6f2;--papel:#fff;--tinta:#1d1d1b;--suave:#66645e;--linha:#e3e0d8;--acento:#1f5f4a;--feito:#8a877f}
@media (prefers-color-scheme:dark){:root{--fundo:#171716;--papel:#21211f;--tinta:#ecebe6;--suave:#a5a39b;--linha:#34332f;--acento:#7cc4a6;--feito:#77756e}}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--tinta);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:32px 16px 96px}
h1{font-size:26px;line-height:1.2;margin:0 0 8px}
h2{font-size:18px;margin:40px 0 12px}
h2 small{font-weight:400;color:var(--suave);font-size:14px;margin-left:6px}
.lead{color:var(--suave);margin:0 0 24px;max-width:62ch}
.passos{background:var(--papel);border:1px solid var(--linha);border-radius:10px;padding:16px 20px;margin-bottom:16px}
.passos ol{margin:0;padding-left:20px}
.passos li{margin:6px 0}
code{font:13px ui-monospace,Menlo,monospace;background:var(--fundo);padding:1px 5px;border-radius:4px;word-break:break-all}
kbd{font:12px ui-monospace,Menlo,monospace;border:1px solid var(--linha);border-bottom-width:2px;border-radius:4px;padding:0 5px;background:var(--papel)}
.total{position:sticky;top:0;z-index:2;background:var(--fundo);padding:10px 0;border-bottom:1px solid var(--linha);display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.barra{flex:1;min-width:160px;height:8px;background:var(--linha);border-radius:99px;overflow:hidden}
.barra i{display:block;height:100%;width:0;background:var(--acento);transition:width .2s}
.total b{font-variant-numeric:tabular-nums}
details.ano{background:var(--papel);border:1px solid var(--linha);border-radius:10px;margin:8px 0}
summary{cursor:pointer;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;list-style:none}
summary::-webkit-details-marker{display:none}
summary .t{font-weight:600}
summary .prog{color:var(--suave);font-variant-numeric:tabular-nums;font-size:14px}
details.ano.completo summary .prog{color:var(--acento);font-weight:600}
details ol{list-style:none;margin:0;padding:0 8px 8px}
details li{display:grid;grid-template-columns:28px 110px 52px 1fr;gap:8px;align-items:baseline;padding:6px 8px;border-top:1px solid var(--linha)}
details li a{color:var(--acento);font-weight:600;text-decoration:none;font-variant-numeric:tabular-nums}
details li a:hover{text-decoration:underline}
details li .data{color:var(--suave);font-variant-numeric:tabular-nums;font-size:13px}
details li .dist{font-size:13px;overflow-wrap:anywhere}
details li.ok a,details li.ok .dist{color:var(--feito)}
details li.ok a{text-decoration:line-through}
input{width:16px;height:16px;accent-color:var(--acento)}
button{font:inherit;font-size:13px;border:1px solid var(--linha);background:var(--papel);color:var(--tinta);border-radius:6px;padding:4px 10px;cursor:pointer}
@media (max-width:520px){details li{grid-template-columns:24px 1fr}details li .data,details li .dist{grid-column:2}}
</style>
</head>
<body>
<main>
<h1>Resoluções tarifárias da ANEEL, 1998 a 2010</h1>
<p class="lead">{{TOTAL}} atos que homologam tarifas de distribuidoras, para baixar à mão. Com eles, o gráfico da mediana da tarifa residencial passa a começar em 1998. Comece pela etapa 1: sozinha, ela já estende a série até 2004.</p>
<div class="passos">
<ol>
<li>Clique no link: o PDF abre numa aba nova. A linha fica riscada e o progresso fica guardado neste navegador.</li>
<li>Na aba do PDF, tecle <kbd>⌘</kbd><kbd>S</kbd> e depois <kbd>Enter</kbd>. Na primeira vez, escolha a pasta <code>~/scrutiniums/coleta/resolucoes-aneel-1998-2010/pdf</code>; o Safari lembra a pasta nas seguintes. Feche a aba com <kbd>⌘</kbd><kbd>W</kbd> e volte para esta página.</li>
<li>Se a ANEEL mostrar uma verificação de segurança, responda como faria normalmente e continue.</li>
<li>Ao terminar uma etapa (ou quando quiser enviar o que já baixou), dê dois cliques em <code>enviar_pdfs.command</code>, nesta mesma pasta. Ele confere os arquivos e envia para o GitHub.</li>
</ol>
</div>
<div class="total" role="status"><b id="feitos">0</b> de {{TOTAL}} baixados<div class="barra"><i id="barra"></i></div><button id="limpar" type="button">Zerar progresso</button></div>
{{SECOES}}
</main>
<script>
(function(){
  var CHAVE='aneel-res-1998-2010-baixados', ANOS={{ANOS}};
  var feitos={};
  try{feitos=JSON.parse(localStorage.getItem(CHAVE)||'{}')||{};}catch(e){feitos={};}
  function salvar(){try{localStorage.setItem(CHAVE,JSON.stringify(feitos));}catch(e){}}
  var itens=[].slice.call(document.querySelectorAll('li[data-arq]'));
  function atualizar(){
    var total=0;
    ANOS.forEach(function(ano){
      var bloco=document.querySelector('details[data-ano="'+ano+'"]');
      var lis=bloco.querySelectorAll('li'), n=0;
      lis.forEach(function(li){if(feitos[li.dataset.arq])n++;});
      total+=n;
      bloco.querySelector('[data-prog]').textContent=n+' de '+lis.length;
      bloco.classList.toggle('completo',n===lis.length);
    });
    document.getElementById('feitos').textContent=total;
    document.getElementById('barra').style.width=(100*total/itens.length)+'%';
  }
  itens.forEach(function(li){
    var cb=li.querySelector('input'), a=li.querySelector('a'), arq=li.dataset.arq;
    function marcar(v){if(v)feitos[arq]=1;else delete feitos[arq];cb.checked=!!v;li.classList.toggle('ok',!!v);salvar();atualizar();}
    cb.checked=!!feitos[arq];li.classList.toggle('ok',!!feitos[arq]);
    cb.addEventListener('change',function(){marcar(cb.checked);});
    a.addEventListener('click',function(){marcar(true);});
    a.addEventListener('auxclick',function(){marcar(true);});
  });
  document.getElementById('limpar').addEventListener('click',function(){
    if(!window.confirm('Zerar o progresso marcado nesta página? Os arquivos baixados não são apagados.'))return;
    feitos={};salvar();itens.forEach(function(li){li.classList.remove('ok');li.querySelector('input').checked=false;});atualizar();
  });
  var primeiro=document.querySelector('details.ano:not(.completo)');
  atualizar();
  primeiro=document.querySelector('details.ano:not(.completo)');
  if(primeiro)primeiro.open=true;
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
