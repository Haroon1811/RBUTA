import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { SessionProvider } from '../lib/session';
import { StoreProvider } from '../lib/store';
import { theme } from '../lib/theme';

const header = { headerStyle: { backgroundColor: theme.paper }, headerTintColor: theme.ink, headerShadowVisible: false };

export default function RootLayout() {
  return (
    <StoreProvider>
      <SessionProvider>
        <StatusBar style="dark" />
        <Stack screenOptions={{ headerShown: false }}>
          <Stack.Screen name="(tabs)" />
          <Stack.Screen name="lesson/[id]" options={{ headerShown: true, title: 'Lesson', ...header }} />
          <Stack.Screen name="server" />
          <Stack.Screen name="admin-library" options={{ headerShown: true, title: 'Library admin', ...header }} />
        </Stack>
      </SessionProvider>
    </StoreProvider>
  );
}