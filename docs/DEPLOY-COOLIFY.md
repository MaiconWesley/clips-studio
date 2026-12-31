# Clips Studio web no Coolify (clips.mwms.com.br)

Um único serviço (`engine`, porta 8765): o Python serve a API e a
interface web compilada, atrás de **login obrigatório** — nenhuma página,
API, mídia ou download abre sem autenticação; só a tela `/login` é pública.

IA via **OpenRouter**. Não há Ollama nem IA local neste deploy.

## Variáveis de ambiente (Coolify → Environment Variables)

| Variável | Valor |
|---|---|
| `ADMIN_EMAIL` | `mwm.maicon@gmail.com` |
| `ADMIN_PASSWORD` | senha de acesso escolhida pelo admin (**obrigatória**; sem ela a tela de login avisa e ninguém entra) |
| `OPENROUTER_API_KEY` | chave de https://openrouter.ai/keys |
| `OPENROUTER_MODEL` | modelo, ex. `openai/gpt-4o-mini` (padrão) |
| `SESSION_SECRET` | opcional; assina o cookie de sessão |
| `ALLOWED_HOSTS` | `clips.mwms.com.br,www.clips.mwms.com.br,127.0.0.1,localhost` |

Nunca coloque senha/chave no código, no chat ou em arquivo do repositório.

## Coolify

- Projeto **Processador de Videos** → app do repo `MaiconWesley/clips-studio`,
  branch `main`, Build Pack **Docker Compose**, arquivo `/docker-compose.yml`.
- Domínio no serviço **engine**: `http://clips.mwms.com.br`
  (http porque o Cloudflare está em modo flexível e entrega o HTTPS ao
  visitante — mesmo arranjo do games.mwms.com.br).
- Porta exposta: `8765`.
- Volume `clips-data` em `/data` (downloads, clipes e banco persistem).
- Depois de preencher `ADMIN_PASSWORD` e `OPENROUTER_API_KEY`: **Redeploy**.
- Acesso: https://clips.mwms.com.br → tela de login → e-mail + senha do admin.
  Sair: `/logout`.
