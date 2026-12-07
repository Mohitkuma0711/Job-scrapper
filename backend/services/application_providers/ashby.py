from backend.services.application_providers.base import ApplicationProvider


class AshbyApplicationProvider(ApplicationProvider):
    key = "ashby"
    label = "Ashby"
    submission_message = "No authorized Ashby application-submit integration is configured. Continue on the employer website."
