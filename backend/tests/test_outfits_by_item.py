from uuid import uuid4

import pytest

from app.models.item import ClothingItem, ItemStatus


async def _item(db_session, user_id, item_type):
    item = ClothingItem(
        id=uuid4(),
        user_id=user_id,
        type=item_type,
        image_path=f"test/{item_type}.jpg",
        status=ItemStatus.ready,
    )
    db_session.add(item)
    await db_session.commit()
    return str(item.id)


async def _studio(client, auth_headers, items, name):
    response = await client.post(
        "/api/v1/outfits/studio", json={"items": items, "name": name}, headers=auth_headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.asyncio
async def test_lists_only_outfits_that_include_the_item(
    client, auth_headers, db_session, test_user
):
    shirt = await _item(db_session, test_user.id, "t-shirt")
    jeans = await _item(db_session, test_user.id, "jeans")
    skirt = await _item(db_session, test_user.id, "skirt")

    with_shirt = await _studio(client, auth_headers, [shirt, jeans], "Shirt and jeans")
    also_shirt = await _studio(client, auth_headers, [shirt, skirt], "Shirt and skirt")
    await _studio(client, auth_headers, [jeans], "Just jeans")

    response = await client.get(
        "/api/v1/outfits", params={"item_id": shirt}, headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {o["id"] for o in body["outfits"]} == {with_shirt, also_shirt}


@pytest.mark.asyncio
async def test_an_item_in_no_outfit_lists_nothing(client, auth_headers, db_session, test_user):
    lonely = await _item(db_session, test_user.id, "scarf")
    response = await client.get(
        "/api/v1/outfits", params={"item_id": lonely}, headers=auth_headers
    )
    assert response.json()["total"] == 0
