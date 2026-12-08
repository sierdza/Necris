import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from websockets.sync.client import ClientConnection

from client.core.api import RequestRejected, ServerApi, ServerError, ServerUnreachable
from client.core.backup import BackupSummary, export_backup
from client.core.storage import (
    Contact,
    ContactState,
    Direction,
    KdfLimits,
    LocalStore,
    MessageStatus,
    StoredFile,
    StoredMessage,
)
from common.crypto import DecryptionError, decrypt, encrypt
from common.identity import Identity, InvalidUserId, id_to_key
from common.messages import (
    MAX_FILES_PER_MESSAGE,
    MAX_POST_BYTES,
    AttachedFile,
    DeliveryReceipt,
    FileMessage,
    MalformedMessage,
    Message,
    PostMessage,
    ProfileMessage,
    TextMessage,
    check_post,
    decode,
    encode,
    is_valid_avatar,
    is_valid_display_name,
    new_message_id,
    post_size,
)
from common.shortcode import (
    InvalidShortCode,
    code_matches,
    format_code,
    normalize_code,
    short_code,
)

SETTING_CODE_ACTIVE_UNTIL = "code_active_until"
SETTING_AUTO_RENEW_CODE = "auto_renew_code"
CODE_RENEW_BEFORE_SECONDS = 12 * 3600
SETTING_THEME = "theme"
THEMES = ("system", "light", "dark")
SETTING_PROFILE_NAME = "profile_name"
SETTING_PROFILE_VERSION = "profile_version"


class MessengerError(Exception):
    pass


class InvalidContactInput(MessengerError):
    pass


class CodeNotFound(MessengerError):
    pass


class CodeMismatch(MessengerError):
    pass


class CannotAddSelf(MessengerError):
    pass


class NotAContact(MessengerError):
    pass


class FileTooLarge(MessengerError):
    pass


class TooManyFiles(MessengerError):
    pass


class InvalidFile(MessengerError):
    pass


class InvalidProfile(MessengerError):
    pass


@dataclass
class SyncResult:
    sent: int = 0
    received: int = 0
    receipts: int = 0
    dropped: int = 0
    offline: bool = False
    code_renewed: bool = False
    profiles: int = 0


class Messenger:
    def __init__(
        self, store: LocalStore, api: ServerApi, clock: Callable[[], float] = time.time
    ) -> None:
        self._store = store
        self._api = api
        self._clock = clock
        self._identity: Identity = store.identity()

    @property
    def my_id(self) -> str:
        return self._identity.id

    @property
    def my_code(self) -> str:
        return format_code(short_code(self.my_id))

    def share_code(self) -> str:
        registration = self._api.register_code()
        self._store.set_setting(SETTING_CODE_ACTIVE_UNTIL, str(registration.expires_at))
        return format_code(registration.code)

    def code_active_until(self) -> float | None:
        value = self._store.get_setting(SETTING_CODE_ACTIVE_UNTIL)
        if value is None or float(value) <= self._clock():
            return None
        return float(value)

    @property
    def auto_renew_code(self) -> bool:
        return self._store.get_setting(SETTING_AUTO_RENEW_CODE) == "1"

    def set_auto_renew_code(self, enabled: bool) -> None:
        self._store.set_setting(SETTING_AUTO_RENEW_CODE, "1" if enabled else "0")

    @property
    def theme(self) -> str:
        value = self._store.get_setting(SETTING_THEME)
        return value if value in THEMES else THEMES[0]

    def set_theme(self, theme: str) -> None:
        if theme not in THEMES:
            raise ValueError(f"Unknown theme: {theme}")
        self._store.set_setting(SETTING_THEME, theme)

    def _renew_code_if_needed(self) -> bool:
        if not self.auto_renew_code:
            return False
        until = self.code_active_until()
        if until is not None and until - self._clock() > CODE_RENEW_BEFORE_SECONDS:
            return False
        self.share_code()
        return True

    def add_contact(self, id_or_code: str, alias: str | None = None) -> Contact:
        user_id = self._resolve(id_or_code)
        if user_id == self.my_id:
            raise CannotAddSelf("You cannot add yourself.")
        existing = self._store.get_contact(user_id)
        if existing is not None and existing.state == ContactState.REQUEST:
            self.accept_request(user_id)
            existing = self._store.get_contact(user_id)
        if existing is None or existing.state == ContactState.BLOCKED:
            if existing is not None:
                self._store.set_avatar(user_id, None)
            contact = Contact(
                user_id=user_id,
                state=ContactState.CONTACT,
                added_at=existing.added_at if existing else self._clock(),
                alias=alias if alias is not None else (existing.alias if existing else None),
            )
        else:
            contact = replace(
                existing,
                state=ContactState.CONTACT,
                alias=alias if alias is not None else existing.alias,
            )
        self._store.save_contact(contact)
        return contact

    def _resolve(self, id_or_code: str) -> str:
        try:
            id_to_key(id_or_code)
            return id_or_code.strip().lower()
        except InvalidUserId:
            pass
        try:
            code = normalize_code(id_or_code)
        except InvalidShortCode as error:
            raise InvalidContactInput("Not a valid user ID or short code.") from error
        try:
            user_id = self._api.lookup_code(code)
        except RequestRejected as error:
            if error.status_code == 404:
                raise CodeNotFound("Short code not found or expired.") from error
            raise
        if not code_matches(user_id, code):
            raise CodeMismatch("Server returned an ID that does not match the code.")
        return user_id

    def contacts(self) -> list[Contact]:
        return self._store.list_contacts(ContactState.CONTACT)

    def requests(self) -> list[Contact]:
        return self._store.list_contacts(ContactState.REQUEST)

    def blocked(self) -> list[Contact]:
        return self._store.list_contacts(ContactState.BLOCKED)

    def contact(self, user_id: str) -> Contact | None:
        return self._store.get_contact(user_id)

    @property
    def server_url(self) -> str:
        return self._store.server_url()

    def change_server(self, url: str, api: ServerApi | None = None) -> None:
        self._store.set_server_url(url)
        self._api.close()
        self._api = api if api is not None else ServerApi(self._identity, base_url=url)

    def open_push(self) -> ClientConnection:
        return self._api.open_push()

    def close(self) -> None:
        self._api.close()
        self._store.close()

    def accept_request(self, user_id: str) -> None:
        contact = self._store.get_contact(user_id)
        if contact is None or contact.state != ContactState.REQUEST:
            return
        self._store.save_contact(replace(contact, state=ContactState.CONTACT))
        for message in self._store.messages_with(user_id):
            if message.direction == Direction.INCOMING:
                self._send_receipt(user_id, message.id)
        try:
            self._share_profile()
        except ServerUnreachable:
            pass

    def block(self, user_id: str) -> None:
        existing = self._store.get_contact(user_id)
        self._store.set_avatar(user_id, None)
        self._store.save_contact(
            Contact(
                user_id=user_id.strip().lower(),
                state=ContactState.BLOCKED,
                added_at=existing.added_at if existing else self._clock(),
                alias=existing.alias if existing else None,
            )
        )
        self._store.delete_conversation(user_id)

    def unblock(self, user_id: str) -> None:
        contact = self._store.get_contact(user_id)
        if contact is not None and contact.state == ContactState.BLOCKED:
            self._store.delete_contact(user_id)

    def set_alias(self, user_id: str, alias: str | None) -> None:
        contact = self._require_contact(user_id)
        self._store.save_contact(replace(contact, alias=alias))

    def set_verified(self, user_id: str, verified: bool = True) -> None:
        contact = self._require_contact(user_id)
        self._store.save_contact(replace(contact, verified=verified))

    def delete_conversation(self, user_id: str) -> None:
        self._store.delete_conversation(user_id)
        self.mark_read(user_id)

    def mark_read(self, user_id: str) -> None:
        contact = self._store.get_contact(user_id)
        if contact is not None and contact.unread:
            self._store.save_contact(replace(contact, unread=0))

    def unread_total(self) -> int:
        return sum(c.unread for c in self.contacts() + self.requests())

    def _require_contact(self, user_id: str) -> Contact:
        contact = self._store.get_contact(user_id)
        if contact is None or contact.state != ContactState.CONTACT:
            raise NotAContact("Not an accepted contact.")
        return contact

    def messages(self, user_id: str) -> list[StoredMessage]:
        return self._store.messages_with(user_id)

    def send_text(self, user_id: str, text: str) -> StoredMessage:
        contact = self._require_contact(user_id)
        message = StoredMessage(
            id=new_message_id(),
            peer_id=contact.user_id,
            direction=Direction.OUTGOING,
            text=text,
            sent_at=self._clock(),
            status=MessageStatus.SENDING,
        )
        self._store.add_message(message)
        return self._deliver(message)

    def send_file(self, user_id: str, name: str, mime: str, data: bytes) -> StoredMessage:
        return self.send_post(user_id, "", [AttachedFile(name, mime, data)])

    def send_post(self, user_id: str, text: str, files: Sequence[AttachedFile]) -> StoredMessage:
        contact = self._require_contact(user_id)
        if len(files) > MAX_FILES_PER_MESSAGE:
            raise TooManyFiles(f"At most {MAX_FILES_PER_MESSAGE} files per message.")
        if post_size(text, files) > MAX_POST_BYTES:
            raise FileTooLarge(f"A message can have at most {MAX_POST_BYTES} bytes.")
        try:
            check_post(text, files)
        except MalformedMessage as error:
            raise InvalidFile("Invalid file name or type, or an empty message.") from error
        message = StoredMessage(
            id=new_message_id(),
            peer_id=contact.user_id,
            direction=Direction.OUTGOING,
            text=text,
            sent_at=self._clock(),
            status=MessageStatus.SENDING,
            files=tuple(StoredFile(f.name, f.mime, len(f.data)) for f in files),
        )
        self._store.add_message(message, [file.data for file in files])
        return self._deliver(message)

    def message(self, message_id: str) -> StoredMessage | None:
        return self._store.get_message(message_id)

    def avatar(self, user_id: str) -> bytes | None:
        return self._store.get_avatar(user_id)

    def attachment(self, message_id: str, index: int = 0) -> bytes | None:
        return self._store.get_file(message_id, index)

    def _deliver(self, message: StoredMessage) -> StoredMessage:
        wire: Message
        if message.has_files:
            files = tuple(
                AttachedFile(file.name, file.mime, self._store.get_file(message.id, i) or b"")
                for i, file in enumerate(message.files)
            )
            wire = PostMessage(message.id, message.sent_at, message.text, files)
        else:
            wire = TextMessage(id=message.id, sent_at=message.sent_at, text=message.text)
        try:
            self._send(message.peer_id, wire)
        except ServerUnreachable:
            return message
        except RequestRejected as error:
            if error.is_temporary:
                return message
            return self._store.update_status(message.id, MessageStatus.FAILED) or message
        self._mark_knows_me(message.peer_id)
        return self._store.update_status(message.id, MessageStatus.SENT) or message

    def _mark_knows_me(self, user_id: str) -> None:
        contact = self._store.get_contact(user_id)
        if contact is not None and not contact.knows_me:
            self._store.save_contact(replace(contact, knows_me=True))

    def save_backup(self, path: str, password: str, kdf: KdfLimits | None = None) -> BackupSummary:
        return export_backup(self._store, path, password, kdf)

    def my_profile(self) -> tuple[str | None, bytes | None]:
        return self._store.get_setting(SETTING_PROFILE_NAME) or None, self._store.get_avatar(
            self.my_id
        )

    def set_profile(self, display_name: str | None, avatar: bytes | None) -> None:
        if display_name is not None and not is_valid_display_name(display_name):
            raise InvalidProfile("Invalid display name.")
        if avatar is not None and not is_valid_avatar(avatar):
            raise InvalidProfile("Invalid avatar.")
        self._store.set_setting(SETTING_PROFILE_NAME, display_name or "")
        self._store.set_avatar(self.my_id, avatar)
        self._store.set_setting(SETTING_PROFILE_VERSION, str(self._profile_version() + 1))
        try:
            self._share_profile()
        except ServerUnreachable:
            pass

    def _profile_version(self) -> int:
        return int(self._store.get_setting(SETTING_PROFILE_VERSION) or 0)

    def _share_profile(self) -> int:
        version = self._profile_version()
        if version == 0:
            return 0
        display_name, avatar = self.my_profile()
        shared = 0
        for contact in self.contacts():
            if not contact.knows_me or contact.profile_sent >= version:
                continue
            profile = ProfileMessage(
                id=new_message_id(),
                sent_at=self._clock(),
                display_name=display_name,
                avatar=avatar,
            )
            try:
                self._send(contact.user_id, profile)
            except RequestRejected:
                continue
            self._store.save_contact(replace(contact, profile_sent=version))
            shared += 1
        return shared

    def _send(self, recipient_id: str, message: Message) -> None:
        self._api.send_packet(recipient_id, encrypt(self._identity, recipient_id, encode(message)))

    def _send_receipt(self, recipient_id: str, message_id: str) -> None:
        receipt = DeliveryReceipt(id=new_message_id(), sent_at=self._clock(), for_id=message_id)
        try:
            self._send(recipient_id, receipt)
        except ServerError:
            pass

    def sync(self) -> SyncResult:
        result = SyncResult()
        try:
            result.code_renewed = self._renew_code_if_needed()
            for message in self._store.pending_outgoing():
                if self._deliver(message).status == MessageStatus.SENT:
                    result.sent += 1
            for packet in self._api.list_packets():
                try:
                    self._process(packet.id, packet.sender_id, result)
                except RequestRejected:
                    continue
            self._share_profile()
        except ServerUnreachable:
            result.offline = True
        return result

    def _process(self, packet_id: str, sender_id: str, result: SyncResult) -> None:
        payload = self._api.download(packet_id)
        contact = self._store.get_contact(sender_id)
        if contact is not None and contact.state == ContactState.BLOCKED:
            result.dropped += 1
        else:
            try:
                message = decode(decrypt(self._identity, sender_id, payload))
            except (DecryptionError, MalformedMessage):
                result.dropped += 1
            else:
                self._handle(sender_id, contact, message, result)
        self._api.acknowledge(packet_id)

    def _handle(
        self, sender_id: str, contact: Contact | None, message: Message, result: SyncResult
    ) -> None:
        if isinstance(message, DeliveryReceipt):
            original = self._store.get_message(message.for_id)
            if (
                original is not None
                and original.direction == Direction.OUTGOING
                and original.peer_id == sender_id
            ):
                self._store.update_status(original.id, MessageStatus.DELIVERED)
                result.receipts += 1
            return

        if isinstance(message, ProfileMessage):
            self._apply_profile(sender_id, contact, message, result)
            return

        if contact is None:
            contact = Contact(user_id=sender_id, state=ContactState.REQUEST, added_at=self._clock())
            self._store.save_contact(contact)
        stored = StoredMessage(
            id=message.id,
            peer_id=sender_id,
            direction=Direction.INCOMING,
            text=message.text if isinstance(message, TextMessage | PostMessage) else "",
            sent_at=message.sent_at,
            status=MessageStatus.RECEIVED,
            received_at=self._clock(),
        )
        files: tuple[AttachedFile, ...] = ()
        if isinstance(message, FileMessage):
            files = (AttachedFile(message.name, message.mime, message.data),)
        elif isinstance(message, PostMessage):
            files = message.files
        stored = replace(
            stored, files=tuple(StoredFile(f.name, f.mime, len(f.data)) for f in files)
        )
        is_new = self._store.add_message(stored, [file.data for file in files])
        contact = self._store.get_contact(sender_id) or contact
        contact = replace(contact, knows_me=True, unread=contact.unread + (1 if is_new else 0))
        self._store.save_contact(contact)
        result.received += 1
        if contact.state == ContactState.CONTACT:
            self._send_receipt(sender_id, message.id)

    def _apply_profile(
        self, sender_id: str, contact: Contact | None, message: ProfileMessage, result: SyncResult
    ) -> None:
        if contact is None:
            result.dropped += 1
            return
        if message.sent_at <= contact.profile_at:
            return
        self._store.set_avatar(sender_id, message.avatar)
        self._store.save_contact(
            replace(
                contact,
                display_name=message.display_name,
                has_avatar=message.avatar is not None,
                profile_at=message.sent_at,
            )
        )
        result.profiles += 1
