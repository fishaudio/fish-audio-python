"""Integration tests for agent data retention and web page knowledge sources.

Each test makes what it needs and deletes it, also when an assertion fails.
"""

import uuid

import pytest

from fishaudio import BadRequestError, UnprocessableEntityError


class TestAgentsIntegration:
    def test_data_retention_round_trip(self, client):
        agents = client.agents
        agent_id = agents.create(name="sdk integration: data retention").agent_id
        try:
            retention = agents.data_retention.get(agent_id)
            assert retention.agent_id == agent_id
            assert "hours" in retention.to_dict() and retention.hours is None
            policy = retention.policy
            assert policy.min_hours <= policy.max_hours

            # A new agent has no sessions, so nothing is shortened.
            updated = agents.data_retention.update(agent_id, hours=policy.min_hours)
            assert updated.hours == policy.min_hours
            assert updated.rescheduled_sessions == 0

            with pytest.raises(UnprocessableEntityError):
                agents.data_retention.update(agent_id, hours=policy.max_hours + 1)

            reset = agents.data_retention.update(agent_id, hours=None)
            assert "hours" in reset.to_dict() and reset.hours is None
        finally:
            agents.delete(agent_id)

    def test_a_web_page_source_is_refreshed(self, client):
        sources = client.agents.knowledge.sources
        # An account can import a page once: a page of its own for each run, so
        # that parallel runs and a leftover of a stopped run do not collide.
        url = f"https://example.com/?run={uuid.uuid4().hex}"
        source = sources.create_from_url(url=url)
        try:
            assert source.source_url == url
            assert source.refresh_frequency == "off"
            assert source.last_fetched_at

            refreshed = sources.refresh(source.knowledge_source_id)
            assert refreshed.knowledge_source_id == source.knowledge_source_id
            assert refreshed.last_fetched_at
            assert refreshed.last_fetched_at != source.last_fetched_at
        finally:
            sources.delete(source.knowledge_source_id)

        file_source = sources.create(source=("hours.md", b"Open 9-5"))
        try:
            with pytest.raises(BadRequestError):
                sources.refresh(file_source.knowledge_source_id)
        finally:
            sources.delete(file_source.knowledge_source_id)
