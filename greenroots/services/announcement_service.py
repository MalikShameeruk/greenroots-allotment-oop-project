"""Site notices and announcements (requirement h)."""

from greenroots.exceptions import NotFoundError
from greenroots.models.announcement import Announcement
from greenroots.models.enums import ActivityCategory, AnnouncementCategory
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.utils.simple_date import SimpleDate


class AnnouncementService:
    """Create, retrieve, update and remove announcements for allotment sites."""

    def __init__(self, store: DataStore, clock: SessionClock):
        self._store = store
        self._clock = clock

    def publish(
        self,
        site_id: str,
        title: str,
        description: str,
        category: AnnouncementCategory,
        publication_date: SimpleDate | str | None = None,
        expiry_date: SimpleDate | str | None = None,
    ) -> Announcement:
        site = self._store.get_site(site_id)
        notice = Announcement(
            self._store.ids.next_id("ANN", width=3),
            site.site_id,
            title,
            description,
            category,
            publication_date or self._clock.today,
            expiry_date,
        )
        site.add_announcement(notice)
        self._store.announcement_site_index[notice.announcement_id] = site.site_id
        self._store.record(self._clock.today, ActivityCategory.ANNOUNCEMENT,
                           f"{notice.announcement_id} published for {site.site_id}: {notice.title}")
        return notice

    def update(
        self,
        announcement_id: str,
        title: str | None = None,
        description: str | None = None,
        category: AnnouncementCategory | None = None,
        publication_date: SimpleDate | str | None = None,
        expiry_date: SimpleDate | str | None = None,
        clear_expiry: bool = False,
    ) -> Announcement:
        notice = self.get(announcement_id)
        if title is not None and title.strip():
            notice.title = title
        if description is not None and description.strip():
            notice.description = description
        if category is not None:
            notice.category = category
        if publication_date:
            notice.publication_date = publication_date
        if clear_expiry:
            notice.expiry_date = None
        elif expiry_date:
            notice.expiry_date = expiry_date
        self._store.record(self._clock.today, ActivityCategory.ANNOUNCEMENT, f"{notice.announcement_id} updated")
        return notice

    def delete(self, announcement_id: str) -> Announcement:
        notice = self.get(announcement_id)
        site_id = self._store.announcement_site_index.pop(notice.announcement_id)
        self._store.record(self._clock.today, ActivityCategory.ANNOUNCEMENT, f"{notice.announcement_id} deleted")
        return self._store.get_site(site_id).remove_announcement(notice.announcement_id)

    def get(self, announcement_id: str) -> Announcement:
        key = announcement_id.strip().upper()
        site_id = self._store.announcement_site_index.get(key)
        if site_id is None:
            raise NotFoundError(f"Announcement '{announcement_id}' was not found.")
        return self._store.get_site(site_id).get_announcement(key)

    def list_announcements(
        self,
        site_id: str | None = None,
        active_only: bool = False,
        category: AnnouncementCategory | None = None,
    ) -> list[Announcement]:
        sites = [self._store.get_site(site_id)] if site_id else list(self._store.sites.values())
        notices = [notice for site in sites for notice in site.announcements]
        if active_only:
            notices = [notice for notice in notices if notice.is_active(self._clock.today)]
        if category is not None:
            notices = [notice for notice in notices if notice.category is category]
        return sorted(notices, key=lambda n: (n.publication_date, n.announcement_id), reverse=True)
