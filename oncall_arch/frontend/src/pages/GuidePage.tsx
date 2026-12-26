// Página "Como o modelo calcula" com exemplo resolvido independente dos cenários em jogo.
import { Link } from "react-router-dom";
import { AppHeader } from "../components/AppHeader";
import { strings } from "../strings";

/** Rota `/guide`: fórmulas exatas e exemplo resolvido ("Rádio Bairro"). */
export function GuidePage() {
  return (
    <div className="min-h-screen bg-app text-fg">
      <AppHeader subtitle={strings.guideTitle} backTo="/" backLabel={strings.backToStart} />

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
        <section className="border-b border-line pb-5">
          <h1 className="text-2xl font-bold text-fg sm:text-3xl">{strings.guideTitle}</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted sm:text-base">
            {strings.guideSubtitle}
          </p>
        </section>

        {/* Resumo das fórmulas */}
        <section className="rounded-token border border-line bg-surface p-4 sm:p-5">
          <h2 className="text-lg font-bold text-accent">Fórmulas usadas em cada rodada</h2>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">1. Uso e saturação</dt>
              <dd className="mt-1 text-muted">
                <code className="rounded bg-surface-2 px-1.5 py-0.5 font-code text-fg">u = carga / capacidade</code>.
                A tela mostra ao vivo a carga, a capacidade e o uso (%) por etapa. Se{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">u &gt;= 1</code>, a etapa satura:
                o tempo bate no teto (5.000 ms) e o excedente{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">carga - capacidade</code> falha.
              </dd>
            </div>
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">2. Ordem das etapas e absorção (borda, cache e fila)</dt>
              <dd className="mt-1 text-muted">
                As requisições passam na ordem{" "}
                <strong className="text-fg">Borda → Aplicação → Cache / Fila → Banco</strong>.
                A <strong>borda</strong> fica antes da aplicação e alivia aplicação e banco no fluxo que atende.
                O <strong>cache</strong> e a <strong>fila</strong> ficam depois da aplicação e aliviam apenas o banco
                no fluxo que atendem. Etapas com absorção{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">f</code> recebem a carga inteira
                e repassam{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">carga_sobrevivente × (1 - f)</code>{" "}
                para as etapas seguintes. Pedidos absorvidos são atendidos com sucesso (não contam como falha).
                Cada etapa ativa também entra no cálculo da disponibilidade.
              </dd>
            </div>
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">3. Tempo de resposta e distância de rede (regra única)</dt>
              <dd className="mt-1 text-muted">
                O tempo do fluxo é a soma de{" "}
                <code className="rounded bg-surface-2 px-1.5 py-0.5 font-code text-fg">tempo_base / (1 - u)</code>{" "}
                das etapas ativas daquele fluxo (sem desconto por acerto de cache), mais a distância efetiva de rede:{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">
                  max(15 ms, distância_base - redução_de_regiões - reduções_das_etapas_deste_fluxo)
                </code>
                . Borda e etapas reduzem apenas os fluxos que atendem; regiões reduzem todos os fluxos.
              </dd>
            </div>
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">4. Disponibilidade efetiva</dt>
              <dd className="mt-1 text-muted">
                Cada etapa ativa com <code className="font-code text-fg">n</code> cópias independentes vale{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">1 - (1 - a)^n</code>.
                Multiplicamos todas as etapas ativas (uma vez cada) e depois por{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">(1 - taxa_de_falha)</code>.
                Valores abaixo de 100% nunca são exibidos como 100,00%.
              </dd>
            </div>
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">5. Custo mensal, contrato reservado e saldo</dt>
              <dd className="mt-1 text-muted">
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">
                  custo_calculado = infra_descontável × multiplicador + itens_fixos
                </code>
                . O desconto do contrato vale também para <strong>regiões</strong> (que entram como
                infraestrutura descontável). Com contrato reservado ativo, o desconto vale apenas até a
                base descontável assinada (crescimento acima dela paga preço cheio), e o valor faturado
                nunca fica abaixo do <strong>piso contratual</strong> (100% da conta assinada). Não é
                permitido assinar contrato cujo prazo passe do fim do jogo; ao vencer, volta sozinho para
                preço por uso e renovar custa esforço. A <strong>dívida (saldo negativo) acumula de rodada
                para rodada</strong>; no cálculo do teto efetivo de cada rodada, o ajuste do saldo é limitado
                de forma simétrica a <strong>±20% do orçamento da rodada</strong>.
              </dd>
            </div>
            <div className="border-b border-line pb-3">
              <dt className="font-code font-bold text-fg">6. Esforço e ensaio único</dt>
              <dd className="mt-1 text-muted">
                Cada troca soma{" "}
                <code className="rounded bg-surface-2 px-1 py-0.5 font-code text-fg">
                  esforço_base + extra_por_dados × nível_de_dados
                </code>
                . Desligar ou reduzir uma etapa também custa esforço para limpar rotas e validar a volta em produção.
                Você tem <strong>1 ensaio por rodada</strong> para medir tempo, disponibilidade e falhas da proposta
                antes de colocar no ar, sem nota nem veredito de meta (proposta inválida não gasta o ensaio).
              </dd>
            </div>
            <div>
              <dt className="font-code font-bold text-fg">7. Nota, requisitos eliminatórios e arredondamento</dt>
              <dd className="mt-1 text-muted">
                Os pesos somam 100 em cada rodada. Entre a meta e a faixa "zera em", a nota cai em linha reta.
                Se um requisito marcado como <strong>Eliminatório</strong> for descumprido, a nota da rodada fica limitada
                ao teto declarado (ex.: 50 pontos). Além disso, <strong>falhas por saturação acima de 20%</strong>{" "}
                caracterizam colapso e limitam a rodada a <strong>20 pontos</strong>. Na exibição, disponibilidade sempre
                arredonda para baixo; tempo e falhas sempre arredondam para cima. Faixas: <strong>S</strong> ≥ 90,{" "}
                <strong>A</strong> ≥ 75, <strong>B</strong> ≥ 55, <strong>C</strong> abaixo de 55.
              </dd>
            </div>
          </dl>
        </section>

        {/* Exemplo resolvido: Rádio Bairro */}
        <section className="rounded-token border border-line bg-surface p-4 sm:p-5">
          <p className="font-code text-xs text-muted">Exemplo fictício (fora dos cenários jogáveis)</p>
          <h2 className="mt-1 text-lg font-bold text-accent">Rádio Bairro: conta passo a passo</h2>
          <p className="mt-2 text-sm text-muted">
            Tráfego: <strong>400 pedidos/s</strong> de consulta. Regiões: <strong>Capital (75%, distância base 20 ms)</strong> e{" "}
            <strong>Interior (25%, distância base 80 ms)</strong>.
          </p>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[520px] border-collapse text-left font-code text-xs">
              <thead>
                <tr className="border-b border-line text-muted">
                  <th className="py-2 pr-2">Etapa</th>
                  <th className="py-2 pr-2">Carga</th>
                  <th className="py-2 pr-2">Cap.</th>
                  <th className="py-2 pr-2">u</th>
                  <th className="py-2 pr-2">Conta do tempo</th>
                  <th className="py-2 text-right">Disp.</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-line">
                  <td className="py-2 pr-2 font-ui text-fg">Aplicação (2× 98%)</td>
                  <td className="py-2 pr-2">400/s</td>
                  <td className="py-2 pr-2">1.000/s</td>
                  <td className="py-2 pr-2">0,40</td>
                  <td className="py-2 pr-2">10 / 0,60 = <strong>16,7 ms</strong></td>
                  <td className="py-2 text-right">99,96%</td>
                </tr>
                <tr className="border-b border-line">
                  <td className="py-2 pr-2 font-ui text-fg">Cache (absorve 50%)</td>
                  <td className="py-2 pr-2">400/s</td>
                  <td className="py-2 pr-2">2.000/s</td>
                  <td className="py-2 pr-2">0,20</td>
                  <td className="py-2 pr-2">2 / 0,80 = <strong>2,5 ms</strong></td>
                  <td className="py-2 text-right">99,90%</td>
                </tr>
                <tr>
                  <td className="py-2 pr-2 font-ui text-fg">Banco (recebe 200/s)</td>
                  <td className="py-2 pr-2">200/s</td>
                  <td className="py-2 pr-2">400/s</td>
                  <td className="py-2 pr-2">0,50</td>
                  <td className="py-2 pr-2">16 / 0,50 = <strong>32,0 ms</strong></td>
                  <td className="py-2 text-right">99,70%</td>
                </tr>
              </tbody>
            </table>
          </div>

          <ul className="mt-4 space-y-2 text-sm text-fg">
            <li>
              <strong>Tempo das etapas:</strong> 16,7 + 2,5 + 32,0 = <code className="font-code text-accent">51,2 ms</code>.
            </li>
            <li>
              <strong>Com rede por região:</strong> Capital = 51,2 + 20 = <code className="font-code">71,2 ms</code>;
              Interior = 51,2 + 80 = <code className="font-code">131,2 ms</code>.
            </li>
            <li>
              <strong>Média ponderada:</strong> 0,75 × 71,2 + 0,25 × 131,2 ={" "}
              <code className="font-code text-accent">86,2 ms</code>.
            </li>
            <li>
              <strong>Disponibilidade efetiva:</strong> 0,9996 × 0,9990 × 0,9970 ={" "}
              <code className="font-code text-accent">99,56%</code> (0% de falha por saturação).
            </li>
            <li>
              <strong>Nota parcial de tempo:</strong> meta até 80 ms, zera em 160 ms, peso 40.
              Como 86,2 ms passou 6,2 ms da meta: (160 − 86,2) / (160 − 80) = 0,9225 →{" "}
              <code className="font-code text-accent">36,9 / 40 pontos</code>.
            </li>
            <li>
              <strong>Custo com contrato −20%:</strong> infra descontável R$ 15.000 × 0,80 + item fixo R$ 2.000 ={" "}
              <code className="font-code text-accent">R$ 14.000/mês</code>. Se o orçamento for R$ 18.000, sobram{" "}
              <code className="font-code text-ok">+R$ 4.000</code> no saldo acumulado; na próxima rodada, até{" "}
              <code className="font-code">R$ 3.600</code> (20% de R$ 18.000) podem entrar no teto efetivo.
            </li>
            <li>
              <strong>Esforço com dados nível 2:</strong> migração base 3 + (1 × 2) ={" "}
              <code className="font-code text-accent">5 pontos</code>.
            </li>
          </ul>
        </section>

        <div className="flex justify-end">
          <Link
            to="/"
            className="tap inline-flex items-center rounded-token bg-accent px-5 py-2.5 font-code text-sm font-bold text-on-accent"
          >
            {strings.backToStart}
          </Link>
        </div>
      </main>
    </div>
  );
}
