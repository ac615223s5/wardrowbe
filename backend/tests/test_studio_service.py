from datetime import UTC, date, datetime
from unittest.mock import patch
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.item import ClothingItem, ItemHistory, ItemStatus
from app.models.outfit import OutfitSource, OutfitStatus
from app.models.user import User
from app.services.studio_service import (
    ItemOwnershipError,
    OutfitNotTemplateError,
    StudioService,
)


@pytest_asyncio.fixture
async def studio_user(db_session):
    uid = uuid4()
    user = User(
        id=uid,
        external_id=f"studio-{uid}",
        email=f"studio-{uid}@example.com",
        display_name="Studio Tester",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def wardrobe_items(db_session, studio_user):
    items = []
    for item_type in ["t-shirt", "jeans", "sneakers", "jacket", "dress"]:
        item = ClothingItem(
            id=uuid4(),
            user_id=studio_user.id,
            type=item_type,
            image_path=f"test/{item_type}.jpg",
            status=ItemStatus.ready,
            primary_color="blue",
            wear_count=0,
            wears_since_wash=0,
            needs_wash=False,
        )
        db_session.add(item)
        items.append(item)
    await db_session.commit()
    for item in items:
        await db_session.refresh(item)
    return items


@pytest.mark.asyncio
async def test_create_from_scratch(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id, sneakers.id],
        occasion="casual",
        name="Test outfit",
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    assert outfit.source == OutfitSource.manual
    assert outfit.name == "Test outfit"
    assert outfit.occasion == "casual"
    assert outfit.scheduled_for is None
    assert len(outfit.items) == 3
    assert outfit.feedback is not None
    assert outfit.feedback.accepted is True


@pytest.mark.asyncio
async def test_create_from_scratch_with_authoring_attributes(
    db_session, studio_user, wardrobe_items
):
    service = StudioService(db_session)
    shirt, jeans = wardrobe_items[0], wardrobe_items[1]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id],
        occasion="casual",
        name=None,
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
        season="summer",
        formality="smart-casual",
        palette=["blue", "white"],
        notes="Composed for the lake trip",
    )
    await db_session.commit()

    assert outfit.source == OutfitSource.manual
    assert outfit.season == "summer"
    assert outfit.formality == "smart-casual"
    assert outfit.palette == ["blue", "white"]
    assert outfit.notes == "Composed for the lake trip"


@pytest.mark.asyncio
async def test_create_from_scratch_leaves_authoring_attributes_unset(
    db_session, studio_user, wardrobe_items
):
    service = StudioService(db_session)
    shirt, jeans = wardrobe_items[0], wardrobe_items[1]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id],
        occasion="casual",
        name=None,
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    assert outfit.season is None
    assert outfit.formality is None
    assert outfit.palette is None
    assert outfit.notes is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scheduled_for", "worn_on"),
    [(date(2020, 1, 2), date(2020, 1, 2)), (None, date(2019, 12, 31))],
    ids=["dated", "undated-is-the-users-today"],
)
async def test_create_from_scratch_mark_worn(
    db_session, studio_user, wardrobe_items, scheduled_for, worn_on
):
    studio_user.timezone = "America/Los_Angeles"
    await db_session.commit()
    service = StudioService(db_session)
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]

    with patch("app.utils.timezone.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime(2020, 1, 1, 3, 0, tzinfo=UTC)
        outfit = await service.create_from_scratch(
            user=studio_user,
            item_ids=[shirt.id, jeans.id, sneakers.id],
            occasion="casual",
            name=None,
            scheduled_for=scheduled_for,
            mark_worn=True,
            source_item_id=None,
        )
    await db_session.commit()

    assert outfit.scheduled_for == worn_on
    assert outfit.feedback.worn_at == worn_on
    await db_session.refresh(shirt)
    assert shirt.wear_count == 1
    assert shirt.wears_since_wash == 1
    assert shirt.last_worn_at == worn_on


@pytest.mark.asyncio
async def test_create_from_scratch_rejects_non_owned_items(db_session, studio_user):
    service = StudioService(db_session)
    fake_id = uuid4()

    with pytest.raises(ItemOwnershipError):
        await service.create_from_scratch(
            user=studio_user,
            item_ids=[fake_id],
            occasion="casual",
            name=None,
            scheduled_for=None,
            mark_worn=False,
            source_item_id=None,
        )


@pytest.mark.asyncio
async def test_create_from_scratch_empty_items_raises(db_session, studio_user):
    service = StudioService(db_session)

    with pytest.raises(ValueError, match="items required"):
        await service.create_from_scratch(
            user=studio_user,
            item_ids=[],
            occasion="casual",
            name=None,
            scheduled_for=None,
            mark_worn=False,
            source_item_id=None,
        )


@pytest.mark.asyncio
async def test_clone_to_lookbook(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]

    original = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id, sneakers.id],
        occasion="office",
        name=None,
        scheduled_for=date.today(),
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    clone = await service.clone_to_lookbook(
        user=studio_user,
        source_outfit_id=original.id,
        name="My office look",
    )
    await db_session.commit()

    assert clone.id != original.id
    assert clone.cloned_from_outfit_id == original.id
    assert clone.scheduled_for is None
    assert clone.name == "My office look"
    assert len(clone.items) == len(original.items)


@pytest.mark.asyncio
async def test_clone_to_lookbook_idempotent(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans = wardrobe_items[0], wardrobe_items[1]

    original = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id],
        occasion="casual",
        name=None,
        scheduled_for=date.today(),
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    clone1 = await service.clone_to_lookbook(
        user=studio_user, source_outfit_id=original.id, name="Look A"
    )
    await db_session.commit()

    clone2 = await service.clone_to_lookbook(
        user=studio_user, source_outfit_id=original.id, name="Look B"
    )
    await db_session.commit()

    assert clone1.id == clone2.id


@pytest.mark.asyncio
async def test_clone_not_found_raises(db_session, studio_user):
    service = StudioService(db_session)

    with pytest.raises(LookupError):
        await service.clone_to_lookbook(user=studio_user, source_outfit_id=uuid4(), name="Nope")


@pytest.mark.asyncio
async def test_wear_today(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]

    template = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id, sneakers.id],
        occasion="casual",
        name="Daily look",
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    today = date.today()
    wear = await service.wear_today(user=studio_user, template_id=template.id, scheduled_for=today)
    await db_session.commit()

    assert wear.scheduled_for == today
    assert wear.cloned_from_outfit_id == template.id
    assert len(wear.items) == 3

    await db_session.refresh(shirt)
    assert shirt.wear_count == 1


@pytest.mark.asyncio
async def test_wear_today_defaults_to_the_users_local_day(db_session, studio_user, wardrobe_items):
    studio_user.timezone = "America/Los_Angeles"
    await db_session.commit()
    service = StudioService(db_session)
    shirt = wardrobe_items[0]

    template = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id],
        occasion="casual",
        name="Evening look",
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    with patch("app.utils.timezone.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime(2020, 1, 1, 3, 0, tzinfo=UTC)
        wear = await service.wear_today(
            user=studio_user, template_id=template.id, scheduled_for=None
        )
    await db_session.commit()

    assert wear.scheduled_for == date(2019, 12, 31)
    await db_session.refresh(shirt)
    assert shirt.last_worn_at == date(2019, 12, 31)


@pytest.mark.asyncio
async def test_wear_today_requires_template(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt = wardrobe_items[0]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id],
        occasion="casual",
        name=None,
        scheduled_for=date.today(),
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    with pytest.raises(OutfitNotTemplateError):
        await service.wear_today(user=studio_user, template_id=outfit.id, scheduled_for=None)


@pytest.mark.asyncio
async def test_patch_outfit_name(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt = wardrobe_items[0]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id],
        occasion="casual",
        name="Original",
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    updated = await service.patch_outfit(
        user=studio_user, outfit_id=outfit.id, name="Renamed", items=None
    )
    await db_session.commit()

    assert updated.name == "Renamed"


@pytest.mark.asyncio
async def test_patch_outfit_items(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers = (
        wardrobe_items[0],
        wardrobe_items[1],
        wardrobe_items[2],
    )

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id],
        occasion="casual",
        name="V1",
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    updated = await service.patch_outfit(
        user=studio_user,
        outfit_id=outfit.id,
        name=None,
        items=[shirt.id, jeans.id, sneakers.id],
    )
    await db_session.commit()

    assert len(updated.items) == 3


async def _wear_history(db_session, item_id):
    result = await db_session.execute(select(ItemHistory).where(ItemHistory.item_id == item_id))
    return list(result.scalars().all())


async def _make_worn_outfit(db_session, user, item_ids, worn_on=date(2020, 1, 2)):
    outfit = await StudioService(db_session).create_from_scratch(
        user=user,
        item_ids=item_ids,
        occasion="casual",
        name=None,
        scheduled_for=worn_on,
        mark_worn=True,
        source_item_id=None,
    )
    await db_session.commit()
    return outfit


@pytest.mark.asyncio
async def test_patch_worn_outfit_moves_wears_to_the_new_items(
    db_session, studio_user, wardrobe_items
):
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]
    worn_on = date(2020, 1, 2)
    outfit = await _make_worn_outfit(db_session, studio_user, [shirt.id, jeans.id], worn_on)

    updated = await StudioService(db_session).patch_outfit(
        user=studio_user,
        outfit_id=outfit.id,
        name=None,
        items=[shirt.id, sneakers.id],
    )
    await db_session.commit()

    assert {i.item_id for i in updated.items} == {shirt.id, sneakers.id}
    for item in (shirt, jeans, sneakers):
        await db_session.refresh(item)

    assert jeans.wear_count == 0
    assert jeans.wears_since_wash == 0
    assert jeans.last_worn_at is None
    assert await _wear_history(db_session, jeans.id) == []

    assert sneakers.wear_count == 1
    assert sneakers.wears_since_wash == 1
    assert sneakers.last_worn_at == worn_on
    [history] = await _wear_history(db_session, sneakers.id)
    assert history.outfit_id == outfit.id
    assert history.worn_at == worn_on

    assert shirt.wear_count == 1
    assert len(await _wear_history(db_session, shirt.id)) == 1


@pytest.mark.asyncio
async def test_patch_worn_outfit_keeps_other_wears_of_a_removed_item(
    db_session, studio_user, wardrobe_items
):
    shirt, jeans = wardrobe_items[0], wardrobe_items[1]
    await _make_worn_outfit(db_session, studio_user, [shirt.id, jeans.id], date(2020, 1, 1))
    later = await _make_worn_outfit(db_session, studio_user, [shirt.id, jeans.id], date(2020, 1, 5))

    await StudioService(db_session).patch_outfit(
        user=studio_user, outfit_id=later.id, name=None, items=[shirt.id]
    )
    await db_session.commit()
    await db_session.refresh(jeans)

    assert jeans.wear_count == 1
    assert jeans.wears_since_wash == 1
    assert jeans.last_worn_at == date(2020, 1, 1)


@pytest.mark.asyncio
async def test_patch_worn_outfit_leaves_a_washed_wear_counter_alone(
    db_session, studio_user, wardrobe_items
):
    shirt, jeans = wardrobe_items[0], wardrobe_items[1]
    outfit = await _make_worn_outfit(
        db_session, studio_user, [shirt.id, jeans.id], date(2020, 1, 2)
    )
    await db_session.refresh(jeans)
    jeans.wears_since_wash = 0
    jeans.last_washed_at = date(2020, 1, 3)
    await db_session.commit()

    await StudioService(db_session).patch_outfit(
        user=studio_user, outfit_id=outfit.id, name=None, items=[shirt.id]
    )
    await db_session.commit()
    await db_session.refresh(jeans)

    assert jeans.wear_count == 0
    assert jeans.wears_since_wash == 0


@pytest.mark.asyncio
async def test_patch_outfit_occasion_updates_worn_history(db_session, studio_user, wardrobe_items):
    shirt = wardrobe_items[0]
    outfit = await _make_worn_outfit(db_session, studio_user, [shirt.id])

    updated = await StudioService(db_session).patch_outfit(
        user=studio_user, outfit_id=outfit.id, name=None, items=None, occasion="office"
    )
    await db_session.commit()

    assert updated.occasion == "office"
    [history] = await _wear_history(db_session, shirt.id)
    await db_session.refresh(history)
    assert history.occasion == "office"


@pytest.mark.asyncio
async def test_wore_instead(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers, jacket = (
        wardrobe_items[0],
        wardrobe_items[1],
        wardrobe_items[2],
        wardrobe_items[3],
    )

    original = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id, jeans.id],
        occasion="casual",
        name=None,
        scheduled_for=date.today(),
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    replacement = await service.create_wore_instead(
        user=studio_user,
        original_outfit_id=original.id,
        item_ids=[jacket.id, sneakers.id],
        rating=5,
        comment="Liked this better",
        scheduled_for=None,
    )
    await db_session.commit()

    assert replacement.replaces_outfit_id == original.id
    assert replacement.name is None
    assert len(replacement.items) == 2
    assert replacement.feedback.rating == 5

    await db_session.refresh(original)
    assert original.status == OutfitStatus.rejected


@pytest.mark.asyncio
async def test_wore_instead_idempotent(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt, jeans, sneakers = wardrobe_items[0], wardrobe_items[1], wardrobe_items[2]

    original = await service.create_from_scratch(
        user=studio_user,
        item_ids=[shirt.id],
        occasion="casual",
        name=None,
        scheduled_for=date.today(),
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    r1 = await service.create_wore_instead(
        user=studio_user,
        original_outfit_id=original.id,
        item_ids=[jeans.id, sneakers.id],
        rating=None,
        comment=None,
        scheduled_for=None,
    )
    await db_session.commit()

    r2 = await service.create_wore_instead(
        user=studio_user,
        original_outfit_id=original.id,
        item_ids=[jeans.id, sneakers.id],
        rating=None,
        comment=None,
        scheduled_for=None,
    )
    await db_session.commit()

    assert r1.id == r2.id


@pytest.mark.asyncio
async def test_items_ordered_canonically(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    sneakers, shirt, jeans = wardrobe_items[2], wardrobe_items[0], wardrobe_items[1]

    outfit = await service.create_from_scratch(
        user=studio_user,
        item_ids=[sneakers.id, jeans.id, shirt.id],
        occasion="casual",
        name=None,
        scheduled_for=None,
        mark_worn=False,
        source_item_id=None,
    )
    await db_session.commit()

    types_in_order = [oi.item.type for oi in sorted(outfit.items, key=lambda x: x.position)]
    assert types_in_order.index("t-shirt") < types_in_order.index("jeans")
    assert types_in_order.index("jeans") < types_in_order.index("sneakers")


@pytest.mark.asyncio
async def test_default_name_is_numbered_when_already_taken(db_session, studio_user, wardrobe_items):
    service = StudioService(db_session)
    shirt = wardrobe_items[0]

    async def create(name=None, default_name="Outfit · Nov 22"):
        outfit = await service.create_from_scratch(
            user=studio_user,
            item_ids=[shirt.id],
            occasion="casual",
            name=name,
            scheduled_for=None,
            mark_worn=False,
            source_item_id=None,
            default_name=default_name,
        )
        return outfit.name

    assert await create() == "Outfit · Nov 22"
    assert await create() == "Outfit · Nov 22 2"
    assert await create() == "Outfit · Nov 22 3"
    # A typed name is kept as is, even when it repeats one.
    assert await create(name="Outfit · Nov 22") == "Outfit · Nov 22"
    # Look-alike names don't count as taken numbers.
    assert await create(name="Outfit · Nov 22 brunch") == "Outfit · Nov 22 brunch"
    assert await create() == "Outfit · Nov 22 4"
    # LIKE wildcards in the default are matched literally.
    assert await create(default_name="50%_off") == "50%_off"
    assert await create(default_name="50%_on") == "50%_on"
