# ERE — Teste com todos os perfis (texto político)

Texto original usado como entrada. Resultados de cada perfil para referência de calibração.

## Entrada

> O governo Lula atuou junto a líderes da federação União Progressista para que ela optasse pela neutralidade pelo menos no primeiro turno da eleição presidencial, não fazendo aliança com o pré-candidato do PL, Flávio Bolsonaro (PL).
>
> Interlocutores do presidente Lula afirmam que o pedido de independência foi feito em duas frentes: pelo ministro da articulação política, José Guimarães, e pelo presidente do PT, Edinho Silva.
>
> Guimarães, que foi líder do governo na Câmara e é conhecido por ter bom trânsito com o Centrão, atuou junto aos líderes do PP, Doutor Luizinho (PP-RJ), e do União Brasil, Pedro Lucas Fernandes (União-MA). Já Edinho manteve conversas com os presidentes dos partidos.

Métricas do original: Flesch 44.4, 4 frases, 28 palavras/frase, σ 11.4, 2 passivas, 112 palavras.

## Perfil: default (jornalístico, nível 60)

> O Palácio do Planalto pediu neutralidade à União Progressista — nada de aliança com Flávio Bolsonaro (PL), pelo menos no primeiro turno.
>
> A investida correu em duas frentes. O ministro José Guimarães, responsável pela articulação política, conversou com os líderes do PP, Doutor Luizinho (PP-RJ), e do União Brasil, Pedro Lucas Fernandes (União-MA). Em paralelo, Edinho Silva, presidente do PT, dialogou diretamente com os presidentes das duas siglas.
>
> Guimarães conhece esse terreno. Ex-líder do governo na Câmara, transita com fluência entre as bancadas do Centrão — atributo explorado pelo governo para costurar apoios no Congresso.

Métricas: Flesch 48.4, 6 frases, 16 palavras/frase, σ 8.6, 1 passiva, 96 palavras, score 70.2.

## Perfil: technical (técnico, nível 40)

> O governo federal, sob a gestão Lula, solicitou à federação União Progressista a adoção de posição neutra no primeiro turno da eleição presidencial de 2026. O pedido especifica a não formalização de aliança com o pré-candidato Flávio Bolsonaro (PL).
>
> A operação foi estruturada em duas frentes de articulação:
> 1. Ministro José Guimarães (Articulação Política) — contato com líderes partidários Doutor Luizinho (PP-RJ) e Pedro Lucas Fernandes (União-MA)
> 2. Edinho Silva (presidente do PT) — diálogo direto com os presidentes das siglas
>
> Guimarães possui habilitação política relevante: ex-líder do governo na Câmara dos Deputados, mantém trânsito operacional com as bancadas do Centrão.

Métricas: Flesch 35, 5 frases, 21 palavras/frase, σ 8, 1 passiva, 103 palavras.

## Perfil: corporate (corporativo, nível 50)

> O Governo Federal atuou junto à União Progressista com o objetivo de assegurar a neutralidade da federação no primeiro turno das eleições presidenciais, evitando a formalização de aliança com o pré-candidato Flávio Bolsonaro (PL).
>
> A iniciativa foi conduzida em duas frentes complementares. O ministro José Guimarães, titular da Articulação Política, estabeleceu diálogo com as lideranças do PP e do União Brasil — respectivamente, o deputado Doutor Luizinho (PP-RJ) e o deputado Pedro Lucas Fernandes (União-MA). Simultaneamente, o presidente do Partido dos Trabalhadores, Edinho Silva, manteve interlocução direta com os presidentes das duas legendas.
>
> O ministro Guimarães reúne credenciais relevantes para essa articulação. Ex-líder do governo na Câmara dos Deputados, é reconhecido pela capacidade de diálogo com as bancadas do Centrão.

Métricas: Flesch 26, 6 frases, 20 palavras/frase, σ 11, 3 passivas, 123 palavras.

## Perfil: creative (criativo, nível 75)

> A dez meses da eleição, Lula moveu as peças nos bastidores. O alvo: a União Progressista. O pedido: neutralidade. Nada de aliança com Flávio Bolsonaro — pelo menos até o segundo turno.
>
> Duas frentes, uma missão. De um lado, José Guimarães — o articulador político que já foi líder do governo na Câmara e conhece cada corredor do Centrão como a palma da mão. Ele sentou com Doutor Luizinho (PP) e Pedro Lucas Fernandes (União Brasil) e foi direto: o Planalto quer a federação fora do barco bolsonarista.
>
> Do outro lado, Edinho Silva jogou o jogo institucional. Presidente do PT, foi conversar com os presidentes dos partidos — de igual para igual. Sem intermediários, sem ruído. O recado foi o mesmo. A resposta, por enquanto, é um silêncio que diz muito.

Métricas: Flesch 72, 12 frases, 11 palavras/frase, σ 8, 0 passivas, 128 palavras.

## Perfil: minimal (minimalista, nível 25)

> Lula pediu neutralidade à União Progressista no primeiro turno da eleição. A federação não deve se aliar a Flávio Bolsonaro (PL).
>
> O pedido foi feito em duas frentes. José Guimarães, ministro da articulação política, falou com Doutor Luizinho (PP-RJ) e Pedro Lucas Fernandes (União-MA). Edinho Silva, presidente do PT, conversou com os presidentes dos partidos.
>
> Guimarães foi líder do governo na Câmara e tem bom trânsito com o Centrão.

Métricas: Flesch 66, 6 frases, 12 palavras/frase, σ 3, 0 passivas, 71 palavras.

## Análise comparativa

| Perfil | Nível | Flesch | Frases | Méd w | σ | Passiva | Palavras |
|--------|-------|--------|--------|-------|---|---------|----------|
| Original | — | 44 | 4 | 28 | 11 | 2 | 112 |
| default | 60 | 48 | 6 | 16 | 9 | 1 | 96 |
| technical | 40 | 35 | 5 | 21 | 8 | 1 | 103 |
| corporate | 50 | 26 | 6 | 20 | 11 | 3 | 123 |
| creative | 75 | **72** | 12 | 11 | 8 | 0 | 128 |
| minimal | 25 | 66 | 6 | 12 | 3 | 0 | 71 |

### Observações
- **Flesch mais alto = mais legível.** Creative (72) e minimal (66) são os mais fáceis de ler.
- **Corporate** teve mais passivas (3) por usar linguagem institucional — esperado para o perfil.
- **Minimal** reduziu 37% das palavras (112 → 71) mantendo todos os fatos.
- **Creative** tem o dobro de frases (12 vs 6) com sentenças curtas e coloquiais.
- A similaridade linha-a-linha (SequenceMatcher) é baixa para todos os perfis (~0.2-0.3) porque o refinamento reestrutura parágrafos — isso NÃO afeta a fidelidade factual.
