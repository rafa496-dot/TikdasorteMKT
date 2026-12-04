# TIK DA SORTE — posts diários

Gera as artes diárias no padrão visual atual (tema de Natal, dez/2026):

| Arquivo | Conteúdo |
|---|---|
| 1_atrasados_bahia_maluca_boasorte.png | Lista de atrasados (1º prêmio no geral) |
| 2_atrasados_ptrio_look_nacional.png | idem |
| 3_atrasados_ptsp_lotece_lotep.png | idem |
| 4_palpites_do_dia.png | 4 bichos × 4 milhares |
| 5_bicho_do_dia.png | Bicho em destaque (= 4º palpite) |
| 6_atrasados_federal.png | Só quarta, sábado e domingo |

```bash
pip install -r requirements.txt
python gerar.py                 # hoje (horário de Brasília), com corte às 8h
python gerar.py --data 2026-12-05
```
A saída vai para `posts/AAAA-MM-DD/`, junto com `resumo.txt` e `dados.json`. Se alguma banca vier com dados incompletos, o script sai com código 1 e escreve um ALERTA no `resumo.txt`.

## Fontes
- Bancas: resultadofacil.com.br, 1º prêmio de cada extração, janela de 60 dias.
  Bahia = Paratodos Bahia · Maluca · Boa Sorte (GO) · PT Rio (sem a extração Federal) · Look (GO) · Nacional ·
  PT SP + Bandeirantes · Lotece · Lotep + Paratodos PB. Conferido contra as artes originais de 03/12/2026.
- Federal: API da Caixa (`servicebus2.caixa.gov.br`). O grupo vem das 2 últimas dezenas do 1º bilhete.

## Regras
- Atraso = dias desde o último dia em que o bicho saiu no 1º prêmio; "saiu hoje" vale para sorteios do dia até as 8h.
- Bicho do dia: ordem dos 25 grupos, um por dia (01/12/2026 = Avestruz).
- Palpites: 3 sorteados (semente = data) entre os 12 mais atrasados somando as 9 bancas, mais o bicho do dia.
- É estatística de sorteios passados; cada sorteio é independente.

## Trocar o tema
Substitua `assets/base_*.jpg` por artes do novo tema com o mesmo layout. As fotos dos bichos ficam em `assets/animais/`,
os ícones em `assets/emoji/` e a fonte (Oswald, OFL) em `assets/fonts/`.
