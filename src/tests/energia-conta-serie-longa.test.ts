import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ContaDeLuzPage from "@/app/setor-eletrico/conta-de-luz/page";
import { fimPisCofinsEmbutido, linhasEvolucao, linhasSerieLonga, resumoSerieReal } from "@/lib/energia/conta";
import type { ContaGold } from "@/lib/energia/tipos-conta";

/**
 * Série longa da mediana B1 (pedido do dono de 30/11/2026: estender o gráfico "Como a mediana mudou" para antes de 2010 com as
 * resoluções da ANEEL). Invariantes: a emenda não sobrepõe meses, cada trecho diz sua origem, universo e ressalvas, e os números da
 * nota saem da gold, não de texto fixo.
 */
const raiz = process.cwd();
const gold = JSON.parse(readFileSync(join(raiz, "public/energia/gold/conta.json"), "utf-8")) as ContaGold;
const t = gold.tarifas;
const res = t.evolucao_resolucoes;

describe("série longa da mediana B1 (resoluções da ANEEL + dados abertos)", () => {
  it("a gold traz o trecho das resoluções, que para antes do primeiro mês com mediana nos dados abertos", () => {
    expect(res).toBeTruthy();
    const abertos = linhasEvolucao(t.evolucao);
    expect(res!.emenda).toBe(abertos[0].m);
    const meses = res!.pontos.map((p) => p[0]);
    expect(meses.every((m) => m < res!.emenda!)).toBe(true);
    expect([...meses].sort()).toEqual(meses);
    // regra de cobertura publicada: todo mês do trecho tem pelo menos o mínimo de concessionárias
    expect(res!.pontos.every(([, n, med]) => med === null || n >= res!.cobertura_minima)).toBe(true);
  });

  it("a junção é contínua, mês a mês, e marca a origem só no trecho das resoluções", () => {
    const longa = linhasSerieLonga(linhasEvolucao(t.evolucao), res);
    for (let i = 1; i < longa.length; i++) {
      const [a0, m0] = longa[i - 1].m.split("-").map(Number);
      const [a1, m1] = longa[i].m.split("-").map(Number);
      expect((a1 - a0) * 12 + (m1 - m0)).toBe(1);
    }
    const n = res!.pontos.length;
    expect(longa.slice(0, n).every((l) => l.origem === "resolucoes")).toBe(true);
    expect(longa.slice(n).every((l) => l.origem === undefined)).toBe(true);
    expect(longa.every((l) => !Number.isNaN(l.mediana ?? 0) && !Number.isNaN(l.real ?? 0))).toBe(true);
  });

  it("o resumo do título e do lead começa no primeiro mês das resoluções", () => {
    const longa = linhasSerieLonga(linhasEvolucao(t.evolucao), res);
    const r = resumoSerieReal(longa, gold.reajustes.comparacao_inflacao?.ultimo_ipca ?? null)!;
    expect(r.inicio).toBe(res!.pontos.find((p) => p[2] !== null)![0]);
    expect(fimPisCofinsEmbutido(longa)).toMatch(/^200[5-7]-\d{2}$/);
  });

  it("sem o trecho das resoluções, a série é a dos dados abertos, igual", () => {
    const abertos = linhasEvolucao(t.evolucao);
    expect(linhasSerieLonga(abertos, null)).toEqual(abertos);
  });

  it("a página diz origem, universo, ressalvas e os downloads, que existem", () => {
    const html = renderToStaticMarkup(createElement(ContaDeLuzPage));
    const i = html.indexOf('data-nota="serie-resolucoes"');
    expect(i).toBeGreaterThan(0);
    const nota = html.slice(i, html.indexOf("</div>", i));
    expect(nota).toContain(`lida de ${res!.fonte.atos_lidos} resoluções da ANEEL`);
    expect(nota).toContain("PIS/PASEP e COFINS");
    expect(nota).toContain("recomposição tarifária extraordinária");
    expect(nota).toContain(`${res!.conferencia_2010.identicas} de ${res!.conferencia_2010.tarifas_comparadas}`);
    for (const d of res!.downloads) {
      expect(nota).toContain(`href="${d}"`);
      expect(existsSync(join(raiz, "public", d))).toBe(true);
    }
    expect(html).not.toMatch(/undefined|NaN/);
  });
});
