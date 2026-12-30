import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { MercadoDetalhe, MercadoGold } from "@/lib/energia/tipos-mercado";

/**
 * Contrato da gold do módulo Mercado (public/energia/gold/mercado.json) nos pontos corrigidos
 * depois da verificação de 01/10/2026: cada teste falharia na gold anterior. Os números
 * esperados vêm de conferências independentes registradas no documento do módulo
 * (docs/observatorios/energia/modulos/mercado.md, seção 4).
 */
const ler = <T,>(...p: string[]): T => JSON.parse(readFileSync(join(process.cwd(), ...p), "utf-8")) as T;
const g = ler<MercadoGold>("public", "energia", "gold", "mercado.json");
const d = ler<MercadoDetalhe>("public", "energia", "series", "mercado_detalhe.json");

describe("mercado: acesso à CCEE autorizado pelo responsável", () => {
  it("decisão registrada com data e painéis no estado do critério de aceite", () => {
    expect(g.acesso_ccee.decisao.situacao).toBe("autorizada");
    expect(g.acesso_ccee.decisao.registrada_em).toBe("2026-10-01");
    expect(g.acesso_ccee.decisao.decidida_em).toBe("2026-10-06");
    for (const p of g.paineis) {
      expect(p.depende_da_ccee, p.id).toBe(true);
      expect(p.estado_dados, p.id).toBe(p.estado_criterio);
      expect(p.limitacoes.some((l) => l.startsWith("Decisão sobre o acesso à CCEE pendente")), p.id).toBe(false);
    }
  });
});

describe("mercado: ACL sem exportação (P032)", () => {
  it("junho de 2023: 38,39% sem a exportação e 39,76% com ela", () => {
    const jun = g.livre_regulado.ccee_mensal.find((x) => x.mes === "2023-06")!;
    expect(jun.acl_pct).toBeCloseTo(38.39, 2);
    expect(jun.acl_com_exportacao_pct).toBeCloseTo(39.76, 2);
    expect(jun.exportacao_mwmed).toBeCloseTo(1480.2, 1);
  });

  it("12 meses até julho de 2026: 42,51% sem e 42,76% com exportação; o KPI é a mesma razão de somas na janela dele", () => {
    const janela = (ini: string, fim: string) => {
      const m = g.livre_regulado.ccee_mensal.filter((x) => x.mes >= ini && x.mes <= fim);
      const acl = m.reduce((s, x) => s + x.acl_mwh!, 0);
      const acr = m.reduce((s, x) => s + x.acr_mwh, 0);
      const exp = m.reduce((s, x) => s + x.exportacao_mwh!, 0);
      return { meses: m.length, sem: (100 * acl) / (acl + acr), com: (100 * (acl + exp)) / (acl + exp + acr) };
    };
    const jul = janela("2025-08", "2026-07");
    expect(jul.meses).toBe(12);
    expect(jul.sem).toBeCloseTo(42.51, 2);
    expect(jul.com).toBeCloseTo(42.76, 2);
    const k = g.livre_regulado.kpis.participacao_acl_ccee_12m!;
    const atual = janela(k.periodo.inicio, k.periodo.fim);
    expect(atual.meses).toBe(12);
    expect(k.valor_pct).toBeCloseTo(atual.sem, 1);
    expect(k.com_exportacao_pct!).toBeCloseTo(atual.com, 1);
  });

  it("consumo contabilizado conferido com 'O consumo contabilizou' do InfoMercado, não com 'Consumo/Geração'", () => {
    const consumo = g.livre_regulado.reconciliacao.infomercado.filter((x) => x.medida === "consumo_contabilizado_mwmed");
    expect(consumo.length).toBeGreaterThan(0);
    // cada edição conferida: o boletim publica MW médio inteiro e o calculado fica dentro da tolerância de 5,5 MW médios
    for (const c of consumo) {
      expect(Number.isInteger(c.publicado), c.numero).toBe(true);
      expect(c.diferenca!, c.numero).toBeCloseTo(c.calculado! - c.publicado!, 3);
      expect(Math.abs(c.diferenca!), c.numero).toBeLessThanOrEqual(5.5);
      expect(c.resultado, c.numero).toBe("aprovado");
    }
    // a edição mais recente sempre entra na conferência
    const ultimo = consumo.reduce((a, b) => (Number(b.numero) > Number(a.numero) ? b : a));
    expect(ultimo.mes).toBe(g.mre_gsf.reconciliacao_infomercado.reduce((a, b) => (Number(b.numero) > Number(a.numero) ? b : a)).mes);
    // conferência independente do documento do módulo (InfoMercado Nº 229, jul/2026), enquanto a edição estiver na gold
    const n229 = consumo.find((x) => x.numero === "229");
    if (n229) {
      expect(n229.publicado).toBe(70238);
      expect(n229.calculado!).toBeCloseTo(70235.7, 1);
    }
    expect(g.livre_regulado.reconciliacao.infomercado.some((x) => x.medida.startsWith("consumo_geracao"))).toBe(false);
  });

  it("participação anual divergente entre EPE e consolidação do MME publicada como ressalva", () => {
    const c = g.livre_regulado.reconciliacao.mme_consolidacao_anual.find((x) => x.ano === "2025")!;
    expect(c.mme_acl_pct).toBe(45.6);
    expect(c.resultado).toBe("ressalva");
  });
});

describe("mercado: SAMP com completude por medida (P032/P033)", () => {
  it("meses finais incompletos dizem por quê, e a reconciliação com a EPE usa o último mês completo", () => {
    const serie = g.livre_regulado.samp_nacional_mensal;
    // os meses incompletos do fim da série, cada um com a ocorrência que o tira da comparação
    let i = serie.length - 1;
    const finais: typeof serie = [];
    while (i >= 0 && !serie[i].completo) finais.unshift(serie[i--]);
    const ultimoCompleto = serie[i];
    expect(ultimoCompleto?.completo).toBe(true);
    for (const m of finais) expect(m.ocorrencias.length, m.mes).toBeGreaterThan(0);
    const rec = g.agentes_migracao.kpis.ucs_livres!.evidencia.reconciliacao!;
    expect(rec.descricao).toContain(`em ${ultimoCompleto.mes}, último mês completo`);
    for (const m of finais) expect(rec.descricao, m.mes).toContain(`${m.mes}:`);
    // o percentual dito é a razão entre as duas contagens da própria frase
    const [, sampTxt, pctTxt, epeTxt] = /: ([\d.]+), ([\d,]+)% das ([\d.]+) da EPE/.exec(rec.descricao)!;
    const n = (t: string) => Number(t.replace(/\./g, "").replace(",", "."));
    expect(n(pctTxt)).toBeCloseTo((100 * n(sampTxt)) / n(epeTxt), 1);
  });
});

describe("mercado: parcelas de carga sem as distribuidoras (P033)", () => {
  it("julho de 2026: 46.751 parcelas e 21.787.337 MWh no ACL; 139 das distribuidoras à parte", () => {
    const u = g.agentes_migracao.parcelas_mensal.find((x) => x.mes === "2026-07")!;
    expect(u.parcelas).toBe(46751);
    expect(u.consumo_acl_mwh).toBe(21787337);
    expect(u.parcelas_distribuidoras).toBe(139);
    expect(u.consumo_distribuidoras_mwh).toBe(29353995);
    expect(u.conferencia_ok).toBe(true);
    expect(g.agentes_migracao.kpis.parcelas_carga!.evidencia.indicador).toContain("sem as parcelas das distribuidoras");
  });

  it("cadastro de perfis com data de modificação do portal, sem data de posição inventada", () => {
    const p = g.agentes_migracao.perfis;
    expect(p.data_referencia).toBeNull();
    // data informada pelo portal (last_modified do CKAN), nunca posterior à captura
    expect(p.data_modificacao_portal).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(p.data_modificacao_portal! <= p.capturado_em!.slice(0, 10)).toBe(true);
    expect("posicao" in p).toBe(false);
  });

  it("desligamentos: ano corrente marcado como parcial", () => {
    const a = g.agentes_migracao.desligamentos_por_ano.filter((x) => x.ano === "2026");
    expect(a.length).toBeGreaterThan(0);
    for (const x of a) {
      expect(x.completo).toBe(false);
      expect(x.meses).toBeGreaterThanOrEqual(1);
      expect(x.meses).toBeLessThanOrEqual(12);
    }
    expect(d.desligamentos_anual.filter((x) => x.ano === "2026").every((x) => !x.completo)).toBe(true);
  });
});

describe("mercado: GSF de 12 meses e InfoMercado (P034)", () => {
  it("divergência com o número de 12 meses do InfoMercado 229 publicada na verificação, e no KPI quando a janela coincide", () => {
    const p = g.paineis.find((x) => x.id === "P034")!;
    const v = p.verificacoes.find((x) => x.nome.startsWith("GSF de 12 meses"))!;
    expect(v.resultado).toBe("ressalva");
    // a verificação cita a edição divergente com o publicado e a razão de energias, lidos da reconciliação
    const dois = (x: number) => x.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const div = g.mre_gsf.reconciliacao_infomercado.filter((c) => c.medida === "gsf_12m_pct" && c.resultado === "ressalva");
    expect(div.length).toBeGreaterThan(0);
    const ult = div.reduce((a, b) => (Number(b.numero) > Number(a.numero) ? b : a));
    expect(v.detalhe).toContain(`${ult.numero}: ${dois(ult.publicado!)}% publicado`);
    expect(v.detalhe).toContain(`${dois(ult.calculado!)}%`);
    // conferência independente do documento do módulo (Nº 229), enquanto a edição estiver na gold
    const n229 = div.find((c) => c.numero === "229");
    if (n229) expect([n229.publicado, dois(n229.calculado!)]).toEqual([92.55, "80,43"]);
    const k = g.mre_gsf.kpis.gsf_12m!;
    if (k.infomercado_12m) {
      expect(k.infomercado_12m.resultado).toBe("ressalva");
      expect(k.evidencia.reconciliacao?.descricao).toContain("DIVERGÊNCIA");
    }
  });
});

describe("mercado: liquidação e pagamento (P035)", () => {
  it("abril de 2025 presente como ausência e meses não informados nulos", () => {
    const abr = g.encargos.liquidacao_mensal.find((x) => x.mes === "2025-04")!;
    expect(abr.situacao).toBe("mes_ausente_na_fonte");
    expect(abr.a_liquidar).toBeNull();
    expect(g.encargos.lacunas_liquidacao).toContain("2025-04");
    for (const x of g.encargos.liquidacao_mensal.filter((y) => y.situacao === "liquidacao_nao_informada")) {
      expect(x.liquidado, x.mes).toBeNull();
      expect(x.inadimplencia, x.mes).toBeNull();
    }
  });

  it("zeros repetidos do pagamento de ESS não aparecem como pagamento nulo", () => {
    const seq = g.encargos.controles_pagamento.series.pagamento_ess[0];
    expect(seq.inicio).toBe("2025-02");
    expect(seq.meses).toBeGreaterThanOrEqual(18);
    const z = g.encargos.pagamento_mensal.filter((x) => x.mes >= seq.inicio && x.mes <= seq.fim);
    expect(z.length).toBe(seq.meses);
    expect(z.every((x) => x.pagamento_ess === null && x.situacao_pagamento_ess === "zero_nao_confirmado")).toBe(true);
  });

  it("ESS de 2025 conferido com a consolidação anual do MME", () => {
    const c = g.encargos.mme.consolidacao_anual.find((x) => x.ano === "2025")!;
    expect(c.resultado).toBe("aprovado");
    expect(c.ccee_rs! / 1e9).toBeCloseTo(1.19, 2);
  });
});

describe("mercado: proveniência", () => {
  it("agregados calculados com natureza CALCULADO, fórmula e período derivado das séries", () => {
    const p = g.proveniencia;
    for (const k of ["risco_hidrologico_acr", "encargos_ccee", "consumo_ccee", "agentes_ccee"] as const) {
      expect(p[k].natureza, k).toBe("CALCULADO");
      expect(p[k].formula, k).toBeTruthy();
    }
    const ag = g.agentes_migracao;
    const fim = [ag.agentes_por_classe_mensal.at(-1)!.mes, ag.associados_fluxos.at(-1)!.mes, ag.parcelas_mensal.at(-1)!.mes].sort().at(-1);
    expect(p.agentes_ccee.periodo_referencia.fim).toBe(fim);
    expect(p.encargos_ccee.periodo_referencia.inicio <= g.encargos.ess_mensal[0].mes).toBe(true);
  });
});
