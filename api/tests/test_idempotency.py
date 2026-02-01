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


@pytest.mark.asyncio
async def test_idempotency_sequential_requests():
    """
    Test that sending the same request sequentially with identical Idempotency-Key
    results in the same note being returned without duplication.
    """
    idempotency_key = str(uuid.uuid4())
    note_text = f"Sequential test {uuid.uuid4()}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        # First request
        response1 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": idempotency_key}
        )

        # Second request with same key
        response2 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": idempotency_key}
        )

        # Third request with same key
        response3 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": idempotency_key}
        )

        assert response1.status_code in [200, 201]
        assert response2.status_code in [200, 201]
        assert response3.status_code in [200, 201]

        data1 = response1.json()
        data2 = response2.json()
        data3 = response3.json()

        # All responses should have the same note ID
        assert data1["id"] == data2["id"] == data3["id"], \
            "Sequential requests with same idempotency key should return same note"

        # All responses should be identical
        assert data1 == data2 == data3, \
            "All responses should be identical"

        print(f"✓ Sequential idempotency test passed: same note returned ({data1['id']})")


@pytest.mark.asyncio
async def test_idempotency_with_different_text():
    """
    Test that the same idempotency key with different request bodies
    returns the same original response (idempotency based on key, not body).
    """
    idempotency_key = str(uuid.uuid4())
    note_text1 = f"Original text {uuid.uuid4()}"
    note_text2 = f"Different text {uuid.uuid4()}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        # First request with text1
        response1 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text1},
            headers={"Idempotency-Key": idempotency_key}
        )

        # Second request with same key but different text
        response2 = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text2},
            headers={"Idempotency-Key": idempotency_key}
        )

        assert response1.status_code in [200, 201]
        assert response2.status_code in [200, 201]

        data1 = response1.json()
        data2 = response2.json()

        # Should get back the original note
        assert data1["id"] == data2["id"], \
            "Same idempotency key should return same note regardless of body"

        # Second response should match first (original text)
        assert data2["text"] == note_text1, \
            "Retried request should return original note text"

        assert data1 == data2, \
            "Responses should be identical"

        print(f"✓ Idempotency with different text test passed: returned original note")


@pytest.mark.asyncio
async def test_idempotency_key_format_validation():
    """
    Test that valid UUID format idempotency keys are accepted.
    """
    valid_uuid = str(uuid.uuid4())
    note_text = f"Test note {uuid.uuid4()}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": valid_uuid}
        )

        assert response.status_code in [200, 201], \
            f"Valid UUID format should be accepted, got {response.status_code}"

        data = response.json()
        assert "id" in data
        assert "text" in data

        print(f"✓ Valid idempotency key format test passed")


@pytest.mark.asyncio
async def test_idempotency_empty_key():
    """
    Test that empty idempotency key is rejected.
    """
    note_text = f"Test note {uuid.uuid4()}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{BASE_URL}/notes",
            json={"text": note_text},
            headers={"Idempotency-Key": ""}
        )

        assert response.status_code == 400, \
            f"Expected 400 for empty Idempotency-Key, got {response.status_code}"

        print(f"✓ Empty idempotency key test passed: request rejected with 400")


@pytest.mark.asyncio
async def test_idempotency_cache_isolation():
    """
    Test that idempotency cache is isolated between different keys.
    Multiple requests with different idempotency keys should create different notes
    even when sent in rapid succession.
    """
    note_text = f"Cache isolation test {uuid.uuid4()}"
    keys = [str(uuid.uuid4()) for _ in range(3)]

    async def create_with_key(key):
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": note_text},
                headers={"Idempotency-Key": key}
            )
            return response.json()

    # Create notes with different keys
    responses = await asyncio.gather(*[create_with_key(key) for key in keys])

    note_ids = [r["id"] for r in responses]

    # All notes should have different IDs
    assert len(set(note_ids)) == len(note_ids), \
        f"Different idempotency keys should create different notes, got IDs: {note_ids}"

    print(f"✓ Cache isolation test passed: created {len(set(note_ids))} unique notes")


@pytest.mark.asyncio
async def test_idempotency_concurrent_different_keys():
    """
    Test that concurrent requests with different idempotency keys
    all succeed and create different notes.
    """
    async def create_note_with_key(key_num):
        key = str(uuid.uuid4())
        text = f"Concurrent test note {key_num} {uuid.uuid4()}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{BASE_URL}/notes",
                json={"text": text},
                headers={"Idempotency-Key": key}
            )
            return response.status_code, response.json()

    # Create 10 concurrent requests with different keys
    results = await asyncio.gather(*[create_note_with_key(i) for i in range(10)])

    status_codes = [r[0] for r in results]
    responses = [r[1] for r in results]

    # All should succeed
    assert all(code in [200, 201] for code in status_codes), \
        f"Expected all requests to succeed, got status codes: {status_codes}"

    # All should have unique IDs
    note_ids = [r["id"] for r in responses]
    assert len(set(note_ids)) == len(note_ids), \
        "Concurrent requests with different keys should create unique notes"

    print(f"✓ Concurrent different keys test passed: created {len(set(note_ids))} unique notes")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "-s"])
