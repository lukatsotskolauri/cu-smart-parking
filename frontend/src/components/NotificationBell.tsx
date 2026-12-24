import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useBookingAction, useBookingBusy } from '../api/bookings';
import { toCall, useMarkAsRead, useNotifications, type Notification } from '../api/notifications';
import { formatDay, formatTime } from '../lib/time';
import { useSessionStore } from '../stores/session';
import { Icon } from './Icon';
import { Popover } from './Popover';
import { ErrorState, LoadingState } from './States';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from './buttons';

export function NotificationBell() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const { data } = useNotifications();
  if (!isLoggedIn) return null;

  const unread = data?.filter((n) => !n.read).length ?? 0;
  return (
    <Popover
      label={unread ? t('notifications.unread', { count: unread }) : t('notifications.title')}
      buttonClassName="relative flex size-11 items-center justify-center rounded-control border border-line hover:bg-accent-soft hover:text-accent-soft-fg"
      button={
        <>
          <Icon name="bell" />
          {unread > 0 && (
            <span className="absolute -top-1.5 -right-1.5 flex animate-pop h-5 min-w-5 items-center justify-center rounded-full bg-status-occupied px-1 text-xs font-bold text-status-occupied-fg">
              {unread > 9 ? '9+' : unread}
            </span>
          )}
        </>
      }
    >
      {() => <NotificationList />}
    </Popover>
  );
}

function NotificationList() {
  const { t } = useTranslation();
  const { data, error, refetch } = useNotifications();
  const { mutate: markAsRead } = useMarkAsRead();

  // Whatever is on the screen counts as read, also when it arrives while the list is open.
  const newestUnread = data?.find((n) => !n.read)?.id;
  useEffect(() => {
    if (newestUnread !== undefined) markAsRead(newestUnread);
  }, [newestUnread, markAsRead]);

  return (
    <div className="grid gap-3">
      <h2 className="font-bold">{t('notifications.title')}</h2>
      {error && <ErrorState error={error} onRetry={() => void refetch()} />}
      {!data && !error && <LoadingState />}
      {data?.length === 0 && (
        <div className="grid justify-items-center gap-2 py-3 text-center text-sm text-fg-muted">
          <span className="grid size-12 place-items-center rounded-full bg-accent-soft text-accent-soft-fg">
            <Icon name="bell" />
          </span>
          <p>{t('notifications.empty')}</p>
        </div>
      )}
      {data && data.length > 0 && (
        <ul className="-mr-2 grid max-h-[60dvh] gap-3 overflow-y-auto pr-2">
          {data.map((notification) => (
            <NotificationItem key={notification.id} notification={notification} />
          ))}
        </ul>
      )}
    </div>
  );
}

function NotificationItem({ notification: n }: { notification: Notification }) {
  const { t } = useTranslation();
  const action = useBookingAction();
  const isBusy = useBookingBusy();
  const time = new Date(n.created_at);
  return (
    <li className="grid gap-2 border-t border-line pt-3 text-sm">
      <p className={n.actions.length > 0 ? 'font-semibold' : 'text-fg-muted'}>
        {t(n.message_key, n.params)}
      </p>
      <p className="text-xs text-fg-muted">
        {formatDay(t, time)}, {formatTime(time)}
      </p>
      {n.actions.length > 0 && (
        <div className="grid grid-cols-2 gap-2">
          {n.actions.map((a, index) => (
            <button
              key={a.label_key}
              type="button"
              disabled={isBusy}
              onClick={() => action.mutate(toCall(a))}
              className={index === 0 ? PRIMARY_BUTTON : SECONDARY_BUTTON}
            >
              {t(a.label_key)}
            </button>
          ))}
        </div>
      )}
      {action.error && <ErrorState error={action.error} />}
    </li>
  );
}
