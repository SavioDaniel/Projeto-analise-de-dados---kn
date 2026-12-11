# Colocando o KN TrackView na nuvem (gratuito, privado, com OneDrive)

**Escolha:** Streamlit Community Cloud (app *privado*, só entra quem você convidar) + OneDrive via Microsoft Graph.
Custo: R$ 0. O código fica num repositório **privado** do GitHub; os segredos ficam só nos *Secrets* da hospedagem.

> ⚠️ Antes de começar: as planilhas têm CNPJs, notas e valores de clientes. Confirme com o TI/compliance da K+N se
> podem ficar em hospedagem externa e em qual OneDrive (pessoal ou corporativo). Se não puderem, rode o app dentro
> da rede da empresa (`python -m streamlit run app.py`) — ele continua lendo a pasta local.

## 1. Contas e segurança
1. GitHub, Streamlit e Microsoft com **verificação em duas etapas** ligada.
2. Crie um repositório **privado** no GitHub e suba o projeto. O `.gitignore` já impede subir `data/usuarios.json`,
   planilhas e estado. Confira em *Settings > General* que está "Private".

## 2. Registrar o aplicativo no Microsoft Entra (uma vez)
1. https://entra.microsoft.com (ou portal.azure.com) > *Registros de aplicativo* > *Novo registro*.
2. Nome: `KN TrackView`. Tipos de conta: "Contas em qualquer diretório organizacional e contas Microsoft pessoais"
   (OneDrive pessoal) **ou** só o seu diretório (OneDrive da empresa).
3. *Autenticação* > *Configurações avançadas* > **Permitir fluxos de cliente público = Sim**.
4. *Permissões de API* > Microsoft Graph > **Delegadas**: `Files.ReadWrite` e `offline_access`.
   (Conta da empresa pode exigir consentimento do administrador/TI.)
5. Copie o **ID do aplicativo (cliente)**.

## 3. Autorizar o acesso ao seu OneDrive
No seu computador, na pasta do projeto:
```
python scripts/onedrive_autorizar.py <ID_DO_APLICATIVO>            # conta pessoal
python scripts/onedrive_autorizar.py <ID_DO_APLICATIVO> <ID_DO_LOCATARIO>   # conta da empresa
```
Abra o endereço mostrado, digite o código e entre com a sua conta (a senha não passa pelo programa).
O script imprime as linhas `ONEDRIVE_...` para os Secrets.

## 4. Pastas no OneDrive
```
KN TrackView/
  Planilhas/<Ano>/<Mês>/Controle de senha 05.12.26.xlsx   <- você salva aqui; o app puxa sozinho
  Estado/                                                  <- o app guarda ocorrências, andamento e usuários
```
O app baixa só arquivos alterados nos últimos 45 dias. Os nomes das pastas podem ser trocados nos Secrets.

## 5. Gerar o hash da senha do administrador
```
python scripts/gerar_usuario.py savio --admin --segredo
```
Digite a senha (escondida). Copie as linhas `ADMIN_...` — é só o **hash**, a senha nunca é gravada.

## 6. Publicar no Streamlit Community Cloud
1. https://share.streamlit.io > *Create app* > repositório privado > arquivo `app.py` > Python 3.12 ou 3.13.
2. *Advanced settings > Secrets*: cole o conteúdo de `deploy/secrets.toml.exemplo` já preenchido.
3. Depois de publicar: *Settings > Sharing* > **"Only specific people can view this app"** e convide os e-mails.
   Assim há duas portas: o convite do Streamlit **e** o login do KN TrackView.
4. Entre como `savio` e cadastre os demais usuários em **Usuários** (senha forte obrigatória).

## 7. Telegram (opcional)
Fale com o @BotFather > `/newbot` > copie o token. Mande uma mensagem ao bot e abra
`https://api.telegram.org/bot<TOKEN>/getUpdates` para ver o `chat.id`. Preencha `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.

## Cuidados e limites
- **Os avisos 35/15 min só disparam enquanto o app está "acordado"** (alguém com a aba aberta). No plano gratuito o app
  dorme após alguns dias sem acesso; deixe uma aba aberta no dia de operação ou use o Telegram.
- O disco da hospedagem é descartável: por isso o estado é salvo no OneDrive (pasta `Estado`).
- O *refresh token* do OneDrive expira se ficar ~90 dias sem uso: rode o passo 3 de novo e atualize o Secret.
- Se a conta Microsoft for da empresa e o TI bloquear o consentimento, peça a aprovação do aplicativo `KN TrackView`.
- Google Drive **não** está implementado nesta versão (somente OneDrive e pasta local).
- Se suspeitar de vazamento: revogue o acesso em https://account.microsoft.com/privacy/app-access (ou "Meus aplicativos"
  na conta da empresa), gere novo token e troque a senha do admin.
