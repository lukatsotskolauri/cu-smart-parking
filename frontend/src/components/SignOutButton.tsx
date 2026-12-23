import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useSessionStore } from '../stores/session';
import { Icon } from './Icon';
import { SMALL_BUTTON } from './buttons';

export function SignOutButton() {
  const { t } = useTranslation();
  const signOut = useSessionStore((s) => s.signOut);
  const queryClient = useQueryClient();
  return (
    <button
      type="button"
      onClick={() => {
        signOut();
        queryClient.removeQueries({ queryKey: ['me'] });
      }}
      className={`flex items-center justify-center gap-2 ${SMALL_BUTTON}`}
    >
      <Icon name="logout" className="size-4" />
      {t('auth.logout')}
    </button>
  );
}
