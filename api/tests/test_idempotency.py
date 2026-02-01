import asyncio
import uuid
import httpx
import pytest


BASE_URL = "http://localhost/api"


@pytest.mark.asyncio
async def test_idempotency_parallel_requests():
    """
    Test that sending the same POST request with identical Idempotency-Key
    5 times in parallel results in a single note being created and all
    responses being identical.
    """
    idempotency_key = str(uuid.uuid4())
    note_text = f"Test note for idempotency {uuid.uuid4()}"

    async def create_note():
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": note_text},
                headers={"Idempotency-Key": idempotency_key}
            )
            return response.status_code, response.json()

    # Send 5 parallel requests with the same idempotency key
    results = await asyncio.gather(*[create_note() for _ in range(5)])

    status_codes = [r[0] for r in results]
    responses = [r[1] for r in results]

    # Check that we got successful responses
    assert all(code in [200, 201] for code in status_codes), \
        f"Expected all status codes to be 200 or 201, got {status_codes}"

    # Check that all responses have the same note ID
    note_ids = [r["id"] for r in responses]
    assert len(set(note_ids)) == 1, \
        f"Expected all responses to have the same note ID, got {note_ids}"

    # Check that all responses are identical
    first_response = responses[0]
    for response in responses[1:]:
        assert response == first_response, \
            f"Expected all responses to be identical, but got differences"

    # Verify the note text matches
    assert first_response["text"] == note_text, \
        f"Expected note text to be '{note_text}', got '{first_response['text']}'"

    # Verify version is present and positive
    assert "version" in first_response, "Expected 'version' in response"
    assert first_response["version"] > 0, "Expected version to be positive"

    print(f"✓ Idempotency test passed: {len(results)} parallel requests created 1 note (ID: {first_response['id']}, version: {first_response['version']})")


@pytest.mark.asyncio
async def test_idempotency_different_keys():
    """
    Test that different idempotency keys create different notes.
    """
    note_text = f"Test note {uuid.uuid4()}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Create first note
        response1 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": str(uuid.uuid4())}
        )

        # Create second note with different key but same text
        response2 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": str(uuid.uuid4())}
        )

        assert response1.status_code in [200, 201]
        assert response2.status_code in [200, 201]

        data1 = response1.json()
        data2 = response2.json()

        # Different idempotency keys should create different notes
        assert data1["id"] != data2["id"], \
            "Different idempotency keys should create different notes"

        assert data1["version"] != data2["version"], \
            "Different notes should have different versions"

        print(f"✓ Different idempotency keys test passed: created 2 different notes")


@pytest.mark.asyncio
async def test_missing_idempotency_key():
    """
    Test that requests without Idempotency-Key header are rejected.
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{BASE_URL}/notes",
            json={"text": "Test note"}
        )

        assert response.status_code == 400, \
            f"Expected 400 for missing Idempotency-Key, got {response.status_code}"

        print(f"✓ Missing idempotency key test passed: request rejected with 400")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "-s"])
