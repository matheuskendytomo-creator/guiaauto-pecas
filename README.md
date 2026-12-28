# GuiaAuto Peças — Automação de Preços (Mercado Livre)

Este pacote contém os arquivos para atualizar os preços do `catalogo.json` automaticamente usando **Python + GitHub Actions** (gratuito).

## Arquivos incluídos
- `catalogo.json`: catálogo com todas as suas 6 peças, os IDs reais `MLB...` do Mercado Livre (`MLB6754026652`, `MLB5300248932`, `MLB3695499807`), seus links de afiliado e os espaços reservados para Shopee/Amazon.
- `atualizar_precos.py`: script em Python puro (sem `pip install`) que consulta a API oficial do Mercado Livre (`https://api.mercadolibre.com/items/{item_id}`) e atualiza `price`, `status` e `price_updated_at`.
- `.github/workflows/atualizar-precos.yml`: rotina que roda a cada 4 horas e salva o `catalogo.json` atualizado automaticamente no repositório.

## Como ativar em 5 minutos
1. Crie um repositório no GitHub e envie esses arquivos (junto com o `guiaauto_pecas.html` renomeado para `index.html`, se quiser hospedar no GitHub Pages / Cloudflare Pages / Vercel).
2. No [Mercado Livre Developers](https://developers.mercadolivre.com.br/), crie um app gratuito para obter seu `ML_ACCESS_TOKEN` (e, se quiser renovação automática, `ML_CLIENT_ID`, `ML_CLIENT_SECRET` e `ML_REFRESH_TOKEN`).
3. No GitHub, vá em **Settings → Secrets and variables → Actions → New repository secret** e adicione `ML_ACCESS_TOKEN` (e opcionalmente os outros três).
4. Vá na aba **Actions**, selecione **Atualizar Preços - GuiaAuto Peças** e clique em **Run workflow** para testar na hora.
5. Para testar localmente no seu PC:
   ```bash
   python atualizar_precos.py --dry-run
   ```
