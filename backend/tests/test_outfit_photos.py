from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import func, select

from app.config import get_settings
from app.models.item import ClothingItem, ItemStatus
from app.models.outfit import Outfit, OutfitPhoto, OutfitSource, OutfitStatus
from app.models.user import User
from app.services.image_service import ImageService


def _jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (60, 90), (200, 80, 40)).save(buf, format="JPEG")
    return buf.getvalue()


def _upload():
    return {"image": ("me.jpg", _jpeg(), "image/jpeg")}


async def _outfit(client: AsyncClient, auth_headers, db_session, user_id) -> str:
    item = ClothingItem(
        id=uuid4(),
        user_id=user_id,
        type="t-shirt",
        image_path="test/t-shirt.jpg",
        status=ItemStatus.ready,
    )
    db_session.add(item)
    await db_session.commit()
    response = await client.post(
        "/api/v1/outfits/studio",
        json={"items": [str(item.id)], "name": "Photo test"},
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _exists(relative_path: str) -> bool:
    return ImageService().get_image_path(relative_path).exists()


async def _photo_paths(db_session, outfit_id) -> list[str]:
    result = await db_session.execute(
        select(OutfitPhoto.image_path).where(OutfitPhoto.outfit_id == outfit_id)
    )
    return list(result.scalars())


@pytest.mark.asyncio
async def test_uploaded_photos_come_back_in_order_with_the_outfit(
    client, auth_headers, db_session, test_user
):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)

    first = await client.post(
        f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers
    )
    second = await client.post(
        f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    body = first.json()
    assert body["image_url"] and body["thumbnail_url"]
    assert "image_path" not in body

    outfit = (await client.get(f"/api/v1/outfits/{outfit_id}", headers=auth_headers)).json()
    assert [p["id"] for p in outfit["photos"]] == [first.json()["id"], second.json()["id"]]

    listed = (await client.get("/api/v1/outfits", headers=auth_headers)).json()["outfits"]
    match = next(o for o in listed if o["id"] == outfit_id)
    assert len(match["photos"]) == 2


@pytest.mark.asyncio
async def test_an_outfit_without_photos_has_an_empty_list(
    client, auth_headers, db_session, test_user
):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    outfit = (await client.get(f"/api/v1/outfits/{outfit_id}", headers=auth_headers)).json()
    assert outfit["photos"] == []


@pytest.mark.asyncio
async def test_rejects_photos_past_the_limit(client, auth_headers, db_session, test_user):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    with patch.object(get_settings(), "max_outfit_photos", 1):
        ok = await client.post(
            f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers
        )
        over = await client.post(
            f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers
        )
    assert ok.status_code == 201
    assert over.status_code == 400
    assert over.json()["detail"]["error_code"] == "OUTFIT_PHOTO_LIMIT"


@pytest.mark.asyncio
async def test_rejects_a_file_that_is_not_an_image(client, auth_headers, db_session, test_user):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    response = await client.post(
        f"/api/v1/outfits/{outfit_id}/photos",
        files={"image": ("notes.txt", b"hello", "text/plain")},
        headers=auth_headers,
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_deleting_a_photo_removes_its_row_and_files(
    client, auth_headers, db_session, test_user
):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    photo = (
        await client.post(
            f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers
        )
    ).json()
    [path] = await _photo_paths(db_session, outfit_id)
    assert _exists(path)

    response = await client.delete(
        f"/api/v1/outfits/{outfit_id}/photos/{photo['id']}", headers=auth_headers
    )
    assert response.status_code == 204
    assert await _photo_paths(db_session, outfit_id) == []
    assert not _exists(path)


@pytest.mark.asyncio
async def test_deleting_an_outfit_removes_its_photo_files(
    client, auth_headers, db_session, test_user
):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    await client.post(f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers)
    [path] = await _photo_paths(db_session, outfit_id)

    response = await client.delete(f"/api/v1/outfits/{outfit_id}", headers=auth_headers)
    assert response.status_code == 204
    count = await db_session.execute(select(func.count()).select_from(OutfitPhoto))
    assert count.scalar_one() == 0
    assert not _exists(path)


@pytest.mark.asyncio
async def test_bulk_deleting_outfits_removes_their_photo_files(
    client, auth_headers, db_session, test_user
):
    outfit_id = await _outfit(client, auth_headers, db_session, test_user.id)
    await client.post(f"/api/v1/outfits/{outfit_id}/photos", files=_upload(), headers=auth_headers)
    [path] = await _photo_paths(db_session, outfit_id)

    response = await client.post(
        "/api/v1/outfits/bulk/delete", json={"outfit_ids": [outfit_id]}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["deleted"] == 1
    assert not _exists(path)


@pytest.mark.asyncio
async def test_cannot_add_photos_to_someone_elses_outfit(
    client, auth_headers, db_session, test_user
):
    other = User(
        id=uuid4(),
        external_id=f"other-{uuid4()}",
        email=f"other-{uuid4()}@example.com",
        display_name="Other",
        is_active=True,
    )
    db_session.add(other)
    await db_session.commit()

    outfit = Outfit(
        user_id=other.id,
        occasion="casual",
        source=OutfitSource.manual,
        status=OutfitStatus.pending,
    )
    db_session.add(outfit)
    await db_session.commit()

    response = await client.post(
        f"/api/v1/outfits/{outfit.id}/photos", files=_upload(), headers=auth_headers
    )
    assert response.status_code == 404
