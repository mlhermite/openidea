//! Subscription windows for connected agents, as the agent itself reports them. This fork never
//! reads an AI tool's login files and never calls a vendor's usage endpoint.
use super::provider::{Driver, ProviderSpec};

pub(super) enum Source {
    Native,
}

impl Source {
    pub(super) fn for_session(spec: &ProviderSpec) -> Option<Self> {
        (spec.service.is_none() && spec.driver != Driver::Acp).then_some(Self::Native)
    }
}
