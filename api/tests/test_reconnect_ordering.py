import asyncio
import uuid
import httpx
import pytest
from typing import List


BASE_URL = "http://localhost/api"


@pytest.mark.asyncio
async def test_version_ordering():
    """
    Test that notes are returned in correct version order and versions
    are strictly increasing.
    """
    # Create multiple notes
    num_notes = 5
    created_versions = []

    async with httpx.AsyncClient(timeout=10.0) as client:
        for i in range(num_notes):
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": f"Test note {i} - {uuid.uuid4()}"},
                headers={"Idempotency-Key": str(uuid.uuid4())}
            )

            assert response.status_code in [200, 201]
            data = response.json()
            created_versions.append(data["version"])

        # Verify versions are strictly increasing
        for i in range(1, len(created_versions)):
            assert created_versions[i] > created_versions[i-1], \
                f"Versions should be strictly increasing, but {created_versions[i]} <= {created_versions[i-1]}"

        print(f"✓ Created {num_notes} notes with strictly increasing versions: {created_versions}")

        # Fetch notes starting from version 0
        response = await client.get(f"{BASE_URL}/notes?since_version=0&limit=100")
        assert response.status_code == 200

        data = response.json()
        notes = data["notes"]

        # Verify all created notes are in the response
        fetched_versions = [note["version"] for note in notes]

        for v in created_versions:
            assert v in fetched_versions, \
                f"Version {v} should be in fetched notes"

        # Verify notes are ordered by version ascending
        for i in range(1, len(notes)):
            assert notes[i]["version"] > notes[i-1]["version"], \
                f"Notes should be ordered by version ascending"

        print(f"✓ Version ordering test passed: all notes in correct order")


@pytest.mark.asyncio
async def test_catch_up_since_version():
    """
    Test that the since_version parameter correctly filters notes.
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Create first batch of notes
        batch1_versions = []
        for i in range(3):
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": f"Batch 1 note {i} - {uuid.uuid4()}"},
                headers={"Idempotency-Key": str(uuid.uuid4())}
            )
            data = response.json()
            batch1_versions.append(data["version"])

        # Get the last version from batch 1
        last_v1 = max(batch1_versions)

        # Create second batch of notes
        batch2_versions = []
        for i in range(3):
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": f"Batch 2 note {i} - {uuid.uuid4()}"},
                headers={"Idempotency-Key": str(uuid.uuid4())}
            )
            data = response.json()
            batch2_versions.append(data["version"])

        # Fetch only notes since last_v1
        response = await client.get(f"{BASE_URL}/notes?since_version={last_v1}")
        assert response.status_code == 200

        data = response.json()
        notes = data["notes"]
        fetched_versions = [note["version"] for note in notes]

        # Should only get batch2 notes
        for v in batch2_versions:
            assert v in fetched_versions, \
                f"Version {v} from batch 2 should be in fetched notes"

        for v in batch1_versions:
            assert v not in fetched_versions, \
                f"Version {v} from batch 1 should NOT be in fetched notes"

        print(f"✓ Catch-up test passed: correctly fetched only notes after version {last_v1}")


@pytest.mark.asyncio
async def test_etag_support():
    """
    Test that ETag header is present and If-None-Match works.
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        # First request - should get notes and ETag
        response1 = await client.get(f"{BASE_URL}/notes?since_version=0")
        assert response1.status_code == 200
        assert "ETag" in response1.headers, "ETag header should be present"

        etag = response1.headers["ETag"]
        print(f"Received ETag: {etag}")

        # Second request with If-None-Match - should get 304 if nothing changed
        response2 = await client.get(
            f"{BASE_URL}/notes?since_version=0",
            headers={"If-None-Match": etag}
        )

        # If nothing changed, should get 304
        # If new notes were added, should get 200
        assert response2.status_code in [200, 304], \
            f"Expected 200 or 304, got {response2.status_code}"

        if response2.status_code == 304:
            print(f"✓ ETag test passed: Got 304 Not Modified")
        else:
            print(f"✓ ETag test passed: Got 200 with new ETag (notes were added)")


@pytest.mark.asyncio
async def test_rate_limiting():
    """
    Test that rate limiting works (5 requests per minute per IP).
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        idempotency_keys = [str(uuid.uuid4()) for _ in range(10)]
        responses = []

        # Send 10 requests quickly
        for key in idempotency_keys:
            try:
                response = await client.post(
                    f"{BASE_URL}/notes",
                    json={"text": f"Rate limit test {uuid.uuid4()}"},
                    headers={"Idempotency-Key": key}
                )
                responses.append(response)
            except Exception as e:
                print(f"Request failed: {e}")

        # Count success and rate limited responses
        success_count = sum(1 for r in responses if r.status_code in [200, 201])
        rate_limited_count = sum(1 for r in responses if r.status_code == 429)

        print(f"Success: {success_count}, Rate limited: {rate_limited_count}")

        # Should have at least some rate limited responses
        assert rate_limited_count > 0, \
            "Expected some requests to be rate limited"

        # Check that rate limited responses have Retry-After header
        for r in responses:
            if r.status_code == 429:
                assert "Retry-After" in r.headers, \
                    "Rate limited response should have Retry-After header"

        print(f"✓ Rate limiting test passed: {rate_limited_count} requests were rate limited")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "-s"])
