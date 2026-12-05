export type WorkspacePreferences = {
  schema: number;
  revision: number;
  locale: 'en' | 'fa';
  experience: 'guided' | 'standard' | 'expert';
  firstBootComplete: boolean;
};
export const defaultPreferences: WorkspacePreferences = {
  schema: 1,
  revision: 0,
  locale: 'en',
  experience: 'standard',
  firstBootComplete: false,
};
