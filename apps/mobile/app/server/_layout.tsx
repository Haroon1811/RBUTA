import { Stack } from 'expo-router';

import { theme } from '../../lib/theme';

export default function ServerLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: true,
        headerStyle: { backgroundColor: theme.paper },
        headerTintColor: theme.ink,
        headerShadowVisible: false,
      }}
    >
      <Stack.Screen name="research" options={{ title: 'Daily research' }} />
      <Stack.Screen name="build" options={{ title: 'Server calculators' }} />
      <Stack.Screen name="understand" options={{ title: 'Account and library' }} />
    </Stack>
  );
}
