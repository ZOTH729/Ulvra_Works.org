use axum::{
    http::StatusCode,
    routing::{get, post},
    Json, Router,
};
use serde::Serialize;

#[derive(Serialize)]
struct HealthResponse {
    status: &'static str,
    service: &'static str,
    engine: &'static str,
    inference: &'static str,
}

#[derive(Serialize)]
struct PendingResponse {
    error: &'static str,
    code: &'static str,
}

pub fn router() -> Router {
    Router::new()
        .route("/api/erased/health", get(health))
        .route("/api/erased/remove", post(remove_background))
        .route("/api/erased/upscale", post(upscale_image))
}

async fn health() -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "ok",
        service: "Erased",
        engine: "rust",
        inference: "not_initialized",
    })
}

// These handlers intentionally remain unavailable until their ONNX inference
// implementations are migrated and tested. The existing Flask endpoints remain
// the production path during this transition.
async fn remove_background() -> (StatusCode, Json<PendingResponse>) {
    (
        StatusCode::SERVICE_UNAVAILABLE,
        Json(PendingResponse {
            error: "O mecanismo Rust de remoção ainda está em implementação.",
            code: "INFERENCE_NOT_READY",
        }),
    )
}

async fn upscale_image() -> (StatusCode, Json<PendingResponse>) {
    (
        StatusCode::SERVICE_UNAVAILABLE,
        Json(PendingResponse {
            error: "O mecanismo Rust de melhoria ainda está em implementação.",
            code: "INFERENCE_NOT_READY",
        }),
    )
}
