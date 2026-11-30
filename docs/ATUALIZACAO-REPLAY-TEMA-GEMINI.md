# ApexPrime — Atualização Replay, Tema e Gemini Retry

## O que mudou

- O botão Replay agora reconstrói os candles históricos de 1 minuto desde o instante de entrada até o encerramento do trade. O gráfico desenha OHLC, move a janela de mercado, mostra entrada, stop inicial/atual, TP1, TP2, preço e PnL estimado/final.
- Controles de reproduzir/pausar, reiniciar, avançar um candle, velocidade de 1 a 120 candles por segundo e controle deslizante para navegar. As marcas verticais destacam entrada, TP1 e saída. O avanço usa `requestAnimationFrame`, sincronizado ao ciclo de atualização do navegador. A taxa real de quadros depende do Android, navegador, tela e economia de energia; o código não força 120 Hz.
- Os candles acompanhados pelo worker são armazenados incrementalmente. Para operações antigas ou com lacunas, o PWA solicita `build_trade_replay` ao Redmi, que reconstrói a sequência pela API pública da Binance.
- Tema `Automático` (segue Android/navegador), `Escuro AMOLED` e `Claro`, salvo em `apex_settings`. TradingView acompanha o tema.
- Efeitos glass/blur, transições, animações dos botões e interruptores, com respeito a `prefers-reduced-motion`.
- Opção `Permitir fallback OpenRouter`. Quando desligada, erros transitórios/de alta demanda do Gemini recebem até 15 tentativas, com 120 segundos entre elas. Após esgotar as tentativas, Telegram é avisado e Groq recebe somente o erro curto, nunca candles ou imagens. Quando o fallback está ligado, a política curta atual (5 tentativas) é mantida antes do OpenRouter.
- Exportação aprofundada: 1D 1.000; 4H 2.000; 1H 5.000; 15M 10.000; 5M 20.000 candles.

## Atualização do Supabase

Seu banco anterior já tem as migrations 001–011. Execute **somente**:

`supabase/migrations/012_candle_replay_theme_gemini_retry.sql`

Ela cria `trade_replay_candles`, adiciona `theme_mode` e `openrouter_fallback_enabled` a `apex_settings`, e libera o comando `build_trade_replay`. Pode ser executada novamente com segurança.

## Atualizar GitHub

1. Faça backup do repositório e preserve `.git`.
2. Extraia o ZIP e copie os arquivos para a raiz do repositório existente, substituindo os arquivos versionados.
3. Preserve seu `frontend/config.js` local com `SUPABASE_URL` e `SUPABASE_ANON_KEY`; não coloque a `service_role` no navegador.
4. Faça commit e push para `main`; aguarde o workflow Pages terminar.

## Atualizar Redmi 6A

No Termux:

```bash
cd ~/ApexPrime
bash scripts/stop-apexprime.sh
git pull --ff-only
bash android/termux/install.sh
chmod 600 .env
python -m compileall -q apexprime
python -m pytest -q
node --check frontend/app.js
node --check frontend/sw.js
bash scripts/start-apexprime.sh
bash scripts/status-apexprime.sh
```

Não é necessária uma nova chave de API nem alteração no `.env`.

## Como testar

1. Abra Histórico e escolha um trade já encerrado.
2. Clique em Replay. Para trades antigos, o worker pode precisar reconstruir os candles; aguarde o status terminar.
3. Use Reproduzir/Pausar, `+1 candle`, Reiniciar, velocidade e slider.
4. Em Configurações, alterne Automático/Escuro/Claro e salve. Automático acompanha a preferência de tema do Android.
5. Desative o fallback OpenRouter e salve. Em caso de erro transitório/de alta demanda do Gemini, o worker registra 15 tentativas a intervalos de 2 minutos e depois envia alerta Telegram resumido pelo Groq.
6. Na aba Testes, solicite exportação aprofundada. Os candles serão baixados em texto com as contagens por timeframe.

## Observações e limites

- A Binance USDⓈ-M Futures limita cada solicitação de klines a 1.500 candles; por isso, o código pagina as consultas até completar as quantidades solicitadas. Trades longos podem ser limitados a 50.000 candles de 1 minuto por replay.
- O replay usa OHLCV de 1 minuto e marca visualmente entrada, TP1 e saída no horário do evento. A vela que contém a saída é incluída inteira para não perder o último movimento, então pode mostrar máxima/mínima ocorrida alguns segundos depois da execução. Não revela a ordem intraminuto de máxima/mínima, nem os ticks do livro de ofertas. Se stop e alvo forem tocados dentro do mesmo candle, a simulação original continua conservadora.
- O PnL em andamento no replay é estimado pelos eventos e OHLC; ao final, o PnL líquido gravado no trade prevalece.
- A disponibilidade de candles antigos depende da API pública da Binance e do acesso do Redmi à API.
- A execução continua exclusivamente em paper trading. Esta atualização não habilita ordens reais.
