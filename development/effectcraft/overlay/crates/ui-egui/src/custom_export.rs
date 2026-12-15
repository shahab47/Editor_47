//! Sticky Render Queue time-span memory helper for EffectCraft 47.

use std::sync::Mutex;

static STICKY_TIME_SPAN: Mutex<Option<&'static str>> = Mutex::new(None);

pub fn set_sticky_time_span(span: &'static str) {
    if let Ok(mut guard) = STICKY_TIME_SPAN.lock() {
        *guard = Some(span);
    }
}

pub fn sticky_time_span() -> Option<&'static str> {
    STICKY_TIME_SPAN.lock().ok().and_then(|g| *g)
}

#[cfg(test)]
mod tests {
    use super::{set_sticky_time_span, sticky_time_span};

    #[test]
    fn remembers_render_queue_time_span() {
        set_sticky_time_span("workArea");
        assert_eq!(sticky_time_span(), Some("workArea"));
        set_sticky_time_span("comp");
        assert_eq!(sticky_time_span(), Some("comp"));
    }
}
