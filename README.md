# KN TrackView 2.0 – painel de cargas do estado de São Paulo

Criado por Sávio Daniel. Python + Streamlit + Plotly + pandas.

## Como rodar (no seu computador)

```
python -m pip install -r requirements.txt
python scripts/baixar_geojson_sp.py
python -m streamlit run app.py
```
Login: usuário `savio` (administrador). A senha **não está escrita em nenhum arquivo**: só o hash dela fica em
`data/usuarios.json`. Para trocar: `python scripts/gerar_usuario.py savio --admin`.

Para colocar na nuvem (gratuito, privado, com OneDrive): leia **`deploy/GUIA_NUVEM.md`**.

## Menu

- **Análise Geral:** filtros, indicadores (inclui **Quantidade (caixas)**), mapa e gráficos configuráveis; todo gráfico
  aceita a medida **Quantidade (caixas)** além de Notas, Loads, Valor e Peso.
- **Críticos:** foco principal. Abas: *Cargas críticas*, *Horário de recebimento*, *Radar de clusters*, *Regras e evidências*.
- **Registro de Ocorrências:** número, motivo, recebedor, load e lembrete (Windows e/ou Telegram).
- **Usuários** (só administrador): cadastrar, redefinir senha e remover usuários.

A edição da planilha dentro do painel foi **removida**: a planilha é só lida.

## De onde vêm as planilhas (as duas opções ficam ativas)

1. **Enviar** a planilha arrastando para a barra lateral.
2. **Pasta**: local (`data/planilhas/Ano/Mês`) ou **OneDrive** (`KN TrackView/Planilhas/Ano/Mês`). Quando o OneDrive está
   configurado, o app sincroniza sozinho e mostra o status na barra lateral.

Google Drive **não** está implementado (apenas OneDrive e pasta local).

## Prioridade por quantidade de caixas (coluna P: Quantidade)

- **Análise Geral:** seção “Quantidade de caixas” com o total, a carga e o cliente com mais caixas, a **ordem de prioridade das
  cargas** e o ranking dos clientes (WMS/Atacadão, Pague Menos, Higa... agrupados pelo nome).
- **Críticos:** aba “📦 Prioridade por quantidade” (só as críticas ou todas), faixa com a carga de maior quantidade, ordenação
  “Maior quantidade (caixas)” e, em cada carga com 2+ entregas, o **cliente com mais caixas** (qualquer cliente, não só
  Atacadão/Carrefour) com barras de caixas por entrega e o aviso se outro cliente fecha o recebimento antes.
- Cliente sem horário cadastrado aparece como “sem horário de recebimento cadastrado” (inclua em `config.MERCADO_POR_NOME`).

## Cargas críticas

Cada Load é um veículo e cada recebedor (CNPJ) é uma entrega. Regras de rede/cluster (tabela em *Regras e evidências*)
mais as novas:

- **Volume:** carga com volume ≥ percentil 75 das cargas do dia **e** ≥ 40 caixas, com 2+ entregas → 🟡; 🟠 se tiver Atacadão/Carrefour.
- **Preferência por volume:** só aparece quando a carga tem **Atacadão ou Carrefour**. Indica a rede com mais caixas e
  avisa se a outra fecha o recebimento antes. Sem essas redes, o campo não aparece.
- **Horário de recebimento:** apertado (< 30 min de folga) → 🟡; não cabe → 🟠; atraso ≥ 60 min → 🔴.

## Horário de recebimento das notas – avisos de 35 e 15 minutos

Para cada entrega o app descobre o **limite de recebimento da NF**:
1. pela observação da nota (“recebimento até as 11:00”, “das 06 às 11hs”, “NF 08 às 12:00 (mercadoria até 15:00)” → 12:00;
   várias notas na mesma entrega → vale a mais apertada);
2. senão, pela tabela `data/referencias/Horario_Recebimento_NF.xlsx` (por mercado; Americanas: rua 17h, shopping 10h);
3. senão, fica “sem limite”.

Depois projeta a chegada em cada parada: saída do CD (padrão 06:00, ajustável por load com “Saída real” ou **Saiu agora**)
+ deslocamento (distância em linha reta × 1,3 ÷ 55 km/h; mesma cidade = 10 min) + minutos parado (padrão 30) em cada
cliente. Ao marcar **Cheguei / Entregue** as horas reais substituem a estimativa e as paradas seguintes são recalculadas
— assim, se um cliente demora, o app percebe que o próximo não cabe mais.

Para quem **não cabe**: **1º aviso 35 min antes** e **2º aviso 15 min antes** do fim do recebimento (faixa no topo, aviso do
navegador e Telegram opcional), e “perdido” depois do limite; cada aviso é dado uma única vez por entrega/dia. O app
sugere uma **ordem melhor** de visitas (até 7 pendentes) e aplica com um clique.

Premissas: tempos são estimativas por distância (não trânsito real); origem padrão São Paulo; os avisos “ao vivo” só valem
se a data da planilha for hoje (ou use “Simular horário” para testar).

## Segurança de usuários

Regras da senha: mínimo de 6 caracteres, 1 letra maiúscula e 1 caractere especial (@ # ! %), sem espaços e sem o nome do
usuário. Hash PBKDF2-SHA256 (600 mil iterações) e bloqueio de 5 min após 5 erros seguidos. O botão “Sugerir uma senha” gera
uma senha longa e aleatória. Para mudar as regras: `MIN_SENHA` e `problemas_da_senha` em `src/auth.py`.
Nunca coloque `data/usuarios.json`, planilhas ou segredos num repositório.

## Tabelas de apoio – `data/referencias/`

`CLuster_e_Redes.xlsx` (recebedor → cluster), `Loja.xlsx` (loja → cidade), `Horario_Recebimento_NF.xlsx` (horário por mercado).

## Estrutura

```
app.py · requirements.txt · .streamlit/config.toml · assets/ · deploy/ (guia da nuvem, modelo de secrets)
data/    cidades_sp.csv · referencias/ · usuarios.json
src/     config · tempo · estado · auth · login · pag_usuarios · onedrive · arquivos · leitura · indicadores · redes
         horarios · recebimento · andamento · alertas · analise · pag_criticos · pag_rotas · pag_ocorrencias
         ocorrencias · entregas · rotas · locais · geo · mapa · graficos · tema · ui · formato
scripts/ gerar_usuario.py · onedrive_autorizar.py · baixar_geojson_sp.py
tests/   python -m pytest
```

## Novidades da v13

- **Base de acompanhamento (status das entregas).** Na barra lateral, em **📥 Base de acompanhamento**, arraste a planilha (abas Acompanhamento / Inicial / Final...) e clique em **🔄 Atualizar status das entregas**. O painel casa pelo **número da NF**; notas **entregues, retiradas ou retornadas** saem dos críticos e as cargas são reavaliadas só com o que falta. A mesma NF em várias datas vale pela data mais nova. O resultado fica em `data/status_notas.json` (o arquivo da base não precisa ficar em pasta nenhuma). Para zerar: marque “Quero apagar o status guardado”.
- **Análise Geral:** quadro 🚚 *Situação das entregas* (notas e caixas entregues x não entregues), mapa **Volume entregue** (agrupa por cidade, recebedor, rede ou load e filtra por situação/recebedor/rede/load) e **ordem de entrega em cartões, acima do mapa**, com caixas por parada. A rota de um veículo sai do **CD Guarulhos** (Rua Estrela d'Oeste, 124). O ponto exato do CD está na linha `CD GUARULHOS` de `data/cidades_sp.csv`.
- **Críticos:** busca pelo número da Load e tabela com as 3 maiores cargas críticas em caixas.
- **Retornos:** nova página com caixas retornadas por rede, motivo, load, cidade e dia.
- **Menu:** botão ☰ no topo troca de página; a barra lateral (seta » no canto esquerdo) ficou só com as configurações, fechada por padrão.
- **Risco previsto:** com a Base Completa carregada, cada carga ganha uma etiqueta 🔮 (baixo, médio, alto) estimada pelo histórico de retorno, reentrega e entrega parcial de cada cliente, rede e cidade (aba “Risco previsto” em Críticos e aba “Padrões” em Retornos). O histórico agora guarda 180 dias.
- **Pergunte ao painel:** botão ❓ ao lado do ☰ abre uma janela com perguntas rápidas respondidas com os números do momento (maior retorno de caixas, carga com maior risco, rede que mais devolve, quem não chega a tempo...) e busca no manual. Sem IA e sem enviar nada para fora. Perguntas em `src/perguntas.py`, manual em `src/ajuda.py`.
- **Desempenho:** atualização automática a cada ~3 min (`config.REFRESH`); o botão “Recarregar dados agora” força na hora.
