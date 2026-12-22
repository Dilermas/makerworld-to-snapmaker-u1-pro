# MakerWorld to Snapmaker U1 Pro

**[Baixar a última versão / Download the latest release](https://github.com/Dilermas/makerworld-to-snapmaker-u1-pro/releases/latest)**

Extensão para Chrome (e outros navegadores Chromium) que converte os perfis de
impressão do **MakerWorld** e projetos do **Bambu Studio** em projetos nativos do
**Snapmaker Orca** para a **Snapmaker U1**.

No MakerWorld aparece um botão **Snapmaker U1 Pro** logo abaixo dos filtros "Todas as
impressoras" e "Cores de impressão". Ao ligá-lo, o botão de download vira
**Converter para Snapmaker U1**. Um clique baixa o arquivo `-U1.3mf`, pronto para
abrir no Snapmaker Orca.

> Da mesma família das nossas extensões para a Anycubic Kobra X, a FlashForge
> Creator 5 e a Creality SPARKX i7. A integração com o MakerWorld vem da
> [MakerWorld to Snapmaker U1](https://github.com/Dragon2203/makerworld-to-snapmaker-u1)
> original (Dragon2203, gwmeek, thadius83); o motor de conversão é outro (veja
> abaixo). Gratuito e sem fins comerciais.

## O que muda em relação à extensão original

A original parte do projeto do autor e troca só o que o Snapmaker Orca recusa.
Esta faz o caminho contrário: parte do **projeto de fábrica da U1** (o mesmo que
o Snapmaker Orca grava num projeto novo) e põe por cima o que o autor mudou.

- Temperaturas, ventoinhas, retração, troca de cabeça, torre de purga e
  acelerações são sempre os da U1, nunca os da impressora de origem.
- O projeto abre com os ajustes do autor marcados como alterações em cima do
  perfil da U1, como se você mesmo tivesse mexido neles.
- Os filamentos entram como perfis de sistema do Snapmaker Orca (Generic PLA,
  PLA Silk, PETG, TPU…), com a cor do autor.
- Aceita projetos que não vieram da Bambu (Anycubic, FlashForge, Creality…).

## O que a conversão faz

| Parte do projeto | O que acontece |
| --- | --- |
| Peças, pintura de cores, placas, objetos, modificadores, ajustes por objeto | Copiados como estão |
| Texto 3D criado pelo autor no Bambu Studio | Continua igual e abre na ferramenta de texto do Snapmaker Orca para editar |
| Impressora | Snapmaker U1 (bico 0.2 / 0.4 / 0.6 / 0.8, igual ao do projeto) |
| Perfil de processo | Perfil Standard da Snapmaker U1 com a altura de camada mais próxima da do autor |
| Ajustes do autor (qualidade, paredes, preenchimento, suporte, topo/fundo, velocidades, costura…) | Aplicados por cima do perfil da Snapmaker U1 |
| Temperaturas, ventoinhas, retração, torre de purga, acelerações | **Ficam de fábrica da Snapmaker U1** (são calibrados para a máquina) |
| Filamentos | Cor do autor + perfil Snapmaker do mesmo material (PLA, PLA Silk, PLA Matte, PETG, TPU…) |
| Volumes de purga entre cores | Os do autor |
| Mesa diferente (A1 mini, H2D, H2S…) | Cada placa é levada para a mesa de 270 × 270 mm |
| G-code já fatiado para a Bambu | Removido |

O arquivo gerado tem a mesma estrutura de um projeto salvo pelo próprio
Snapmaker Orca, inclusive a lista de ajustes alterados
(`different_settings_to_system`). É ela que faz o fatiador mostrar os ajustes
do autor como alterações em cima do perfil da Snapmaker U1.

Tudo roda **no seu navegador**: nenhum arquivo é enviado para servidor nenhum,
não precisa de conta nem de programa extra.

## Instalação

1. Baixe o arquivo `.zip` da [última versão](https://github.com/Dilermas/makerworld-to-snapmaker-u1-pro/releases/latest)
   e descompacte num lugar que não vai apagar.
2. No Chrome, abra `chrome://extensions`.
3. Ligue **Modo do desenvolvedor** (canto superior direito).
4. Clique em **Carregar sem compactação** e escolha esta pasta (a que tem o
   `manifest.json`).
5. Fixe o ícone da extensão na barra.

Convive na mesma página com a extensão original do Snapmaker U1 e com as da
FlashForge C5, da Anycubic Kobra X e da Creality SPARKX i7: ligar o botão de
uma desliga o das outras.

## Como usar

### Direto no MakerWorld

1. Entre na sua conta do MakerWorld e abra um modelo.
2. Em **Arquivos de impressão**, clique no botão **Snapmaker U1 Pro**.
3. Escolha o perfil de impressão que quer converter.
4. Clique em **Converter para Snapmaker U1**.
5. O arquivo `nome-do-perfil-U1.3mf` vai para a pasta Downloads.
6. Abra no Snapmaker Orca, troque os filamentos pelos seus e fatie.

### Arquivo que já está no computador

1. Clique no ícone da extensão.
2. Em **Converter um 3MF que já está no computador**, arraste o `.3mf`.
3. O convertido vai para Downloads e a página mostra o relatório (perfil
   escolhido, filamentos, ajustes do autor aplicados, avisos).

## Avisos que podem aparecer

- **Mais de 4 cores:** a U1 tem 4 cabeças. O projeto abre com todas as cores do
  autor; junte cores no Snapmaker Orca até ficar com 4.
- **Temperaturas incompatíveis:** o fatiador recusa misturar materiais de
  temperaturas muito diferentes; troque os filamentos pelos que vai usar.
- **Mesa de origem maior que a da Snapmaker U1:** confira se as peças cabem.

Sempre confira o projeto no Snapmaker Orca antes de imprimir.

## Para quem quer mexer no código

```
manifest.json            extensão (Chrome/Edge/Brave)
content.js, injected.js  integração com o MakerWorld (herdado da extensão original)
converter.js             etapas, diagnóstico e erros
sn_engine.js             motor de conversão (sem DOM; roda no navegador e no Node)
mw_text.js               texto 3D do Bambu Studio -> texto editável no fatiador
sn_settings.js           configurações padrão
options.*                página de configurações e conversão local
assets/sn/               o que o Snapmaker Orca grava num projeto novo da Snapmaker U1
tools/gerar_perfis.py    regenera assets/sn usando o Snapmaker Orca instalado
tests/convert.cjs        converte um 3MF pela linha de comando (Node)
```

Converter um arquivo no terminal:

```bash
node tests/convert.cjs "/caminho/modelo.3mf"
```

Quando o Snapmaker Orca for atualizado, regenere os perfis:

```bash
python3 tools/gerar_perfis.py
```

## Testes

Conferida com 83 projetos reais (Bambu A1, A1 mini, P1S, P2S, X1C, X2D, H2C,
H2D e H2S, Anycubic, FlashForge, Creality e Prusa; de 1 a 32 cores; bicos 0.4 e
0.6; PLA, PETG, ABS e fibra de carbono): todos converteram e todos fatiaram no
Snapmaker Orca 2.4.2 sem erro. Seis deles foram abertos na janela do Snapmaker
Orca e salvos de novo: o arquivo que ele grava sai igual ao convertido.
Ainda não houve teste de impressão na máquina; se algo sair estranho, abra
uma issue com o link do modelo.

Licenças: MIT (`LICENSE`) e PolyForm Noncommercial para as partes derivadas
(`LICENSE-POLYFORM`). Veja `THIRD_PARTY_NOTICES.md`.
