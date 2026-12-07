from backend.services.application_providers.base import ApplicationProvider


class ExternalApplicationProvider(ApplicationProvider):
    key = "external"
    label = "Employer website"
