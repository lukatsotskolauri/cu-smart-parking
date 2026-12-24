import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useMe } from '../api/auth';
import { Icon } from './Icon';
import { Popover } from './Popover';
import { Avatar, RoleBadges, TrustScore } from './ProfileParts';
import { SignOutButton } from './SignOutButton';
import { SMALL_BUTTON } from './buttons';

export function UserMenu() {
  const { t } = useTranslation();
  const user = useMe();
  if (!user) return null; // on the way to the login page
  return (
    <Popover
      label={t('auth.menu')}
      buttonClassName="shrink-0 rounded-full ring-2 ring-line hover:ring-accent"
      button={<Avatar user={user} className="size-10 text-sm" />}
    >
      {(close) => (
        <div className="stagger grid gap-4">
          <div className="flex items-center gap-3">
            <Avatar user={user} className="size-14 text-lg" />
            <div className="grid min-w-0 gap-1">
              <p className="font-bold">{user.full_name}</p>
              <p className="truncate text-sm text-fg-muted">{user.email}</p>
              <RoleBadges user={user} />
            </div>
          </div>
          <TrustScore score={user.trust_score} />
          <div className="grid gap-2 border-t border-line pt-4">
            <Link
              to="/profile"
              onClick={close}
              className={`flex items-center justify-center gap-2 ${SMALL_BUTTON}`}
            >
              <Icon name="profile" className="size-4" />
              {t('profile.open')}
            </Link>
            <SignOutButton />
          </div>
        </div>
      )}
    </Popover>
  );
}
