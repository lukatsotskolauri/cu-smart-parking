import { useTranslation } from 'react-i18next';
import { useTheme, useUiStore } from '../stores/ui';
import { Icon } from './Icon';
import { ICON_BUTTON } from './buttons';

/** Day or night; the choice is kept on this device. */
export function ThemeSwitch() {
  const { t } = useTranslation();
  const theme = useTheme();
  const setTheme = useUiStore((s) => s.setTheme);
  const label = t(theme === 'dark' ? 'theme.toLight' : 'theme.toDark');
  return (
    <button
      type="button"
      onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
      aria-label={label}
      title={label}
      className={`border border-line ${ICON_BUTTON}`}
    >
      <span key={theme} className="animate-pop">
        <Icon name={theme === 'dark' ? 'moon' : 'sun'} />
      </span>
    </button>
  );
}
