# Raio-X da Mortalidade

**Do que se morre em cada cidade do Brasil**, de 1996 até hoje, com dados oficiais do SUS.

🔗 **Acesse:** https://jmarcelogomesparreira-ship-it.github.io/raiox-da-mortalidade/

| Minha cidade | Brasil |
|---|---|
| ![Minha cidade](docs/cidade.jpg) | ![Brasil](docs/brasil.jpg) |
| **Comparar cidades** | **Ranking das cidades** |
| ![Comparar cidades](docs/comparar.jpg) | ![Ranking](docs/ranking.jpg) |
| **Suicídio e saúde mental** | **Idade e sexo** |
| ![Suicídio e saúde mental](docs/mental.jpg) | ![Idade e sexo](docs/idade.jpg) |

## O que dá para fazer

- **Brasil:** as principais causas de morte, a evolução desde 1996 e a comparação entre estados.
- **Ranking das cidades:** as 5.570 cidades ordenadas por causa (infarto, câncer, trânsito, homicídio, suicídio…), com filtro por estado e tamanho e **taxa ajustada por idade**.
- **Comparar cidades:** até 4 cidades lado a lado (com sugestão das vizinhas), causa por causa, tendência e onde cada uma se destaca.
- **Minha cidade:** um raio-X completo de qualquer município, comparado com o estado e o Brasil, com um resumo em texto, a tendência ano a ano e quem morre (idade e sexo).
- **Idade e sexo:** do que se morre em cada fase da vida e onde os homens morrem mais.
- **Suicídio e saúde mental:** suicídio, álcool e drogas e demências, seguindo as orientações da OMS para divulgar o tema.

## Dados

| Fonte | O que vem dela |
|---|---|
| **SIM — Sistema de Informações sobre Mortalidade** (Ministério da Saúde/DATASUS) | Cerca de 1,3 milhão de declarações de óbito por ano, com a causa básica pela CID-10 e o município de residência |
| **IBGE — SIDRA** | População dos municípios (estimativas anuais, Censos 2010 e 2022) e população por idade e sexo (Censo 2022) |
| **Lista de municípios** ([kelvins/municipios-brasileiros](https://github.com/kelvins/municipios-brasileiros)) | Nomes e coordenadas |

## Como funciona

```
GitHub Actions (todo dia 5, ou no botão)
 ├─ etapa1_baixar_sim.py   27 robôs em paralelo, um por estado: baixam os .dbc do FTP do DATASUS,
 │                         leem cada declaração de óbito e contam por ano × cidade × causa × idade × sexo
 ├─ etapa2_populacao.py    população do IBGE (API SIDRA) + interpolação dos anos sem dado
 └─ etapa3_montar.py       pandas junta tudo, calcula taxas e grava os JSON em dados/
index.html                 site estático (Plotly) que lê os JSON — GitHub Pages
```

- `src/causas.py` agrupa os milhares de códigos da CID-10 em 30 grupos fáceis de entender.
- **Taxa ajustada por idade:** padronização direta com a população do Brasil no Censo 2022 como padrão. Assim uma cidade cheia de idosos não aparece “pior” só por isso.
- O ranking usa a **média dos últimos 5 anos** com dados finais, deixando de fora o pico da covid (2020 e 2021), para reduzir o sobe e desce das cidades pequenas.
- As estimativas de população de 2011–2021 ficaram acima do Censo 2022; esses anos são refeitos ligando o Censo 2010 ao de 2022.
- Se o FTP do DATASUS travar num estado, o resumo salvo em `brutos/` mantém a última versão boa. Para baixar só alguns estados: Actions → *Atualizar dados* → *Run workflow* → campo **estados** (ex.: `AL,SP`).

## Rodar no próprio computador

```bash
pip install -r requirements.txt
python src/etapa1_baixar_sim.py MG     # repita para cada estado
python src/etapa2_populacao.py
python src/etapa3_montar.py
python -m http.server                  # abra http://localhost:8000
```

## Limitações

- O ano mais recente é **preliminar** e pode crescer até a versão final.
- Onde há muita **causa mal definida**, as outras causas ficam subestimadas.
- Parte dos suicídios e homicídios pode estar registrada como “intenção indeterminada”.

---

Precisa conversar? **CVV — 188** (ligação gratuita, 24 h) ou [cvv.org.br](https://cvv.org.br).

Feito por **Marcelo José Gomes Parreira** · [LinkedIn](https://www.linkedin.com/in/marcelo-jos%C3%A9-gomes-parreira-101b352ab) · Licença MIT
