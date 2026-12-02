# Erased Rust Engine

Backend Rust independente para o Erased. Durante a migração, o Flask continua
atendendo o frontend e os endpoints de produção.

## Desenvolvimento

Requisitos: Rust e Cargo.

```bash
cd ErasedBackend/rust
cargo run
```

Por padrão, a API escuta somente em `127.0.0.1:9394`.

Configuração opcional:

- `ERASED_HOST`: endereço de bind. Padrão: `127.0.0.1`.
- `ERASED_PORT`: porta HTTP. Padrão: `9394`.
- `RUST_LOG`: nível de log. Padrão: `erased_engine=info,tower_http=info`.

## Endpoints

- `GET /api/erased/health`: diagnóstico do processo Rust.
- `POST /api/erased/remove`: reservado para a migração do ISNet.
- `POST /api/erased/upscale`: reservado para a migração do Real-ESRGAN.

Os dois endpoints de processamento retornam HTTP 503 intencionalmente até que
a inferência ONNX seja implementada e validada. Não direcione o frontend para
esta API antes disso.

## Plano de migração

1. Implementar validação e decodificação de imagens.
2. Integrar ONNX Runtime e o modelo ISNet.
3. Integrar Real-ESRGAN, mantendo o processamento em blocos.
4. Testar memória, concorrência e formatos.
5. Só então trocar o roteamento de produção e remover a implementação Python.
