import { Tabs } from 'expo-router';
import { Text } from 'react-native';

import { theme } from '../../lib/theme';

const icon = (glyph: string) =>
  function TabIcon({ color }: { color: string }) {
    return <Text style={{ color, fontSize: 18 }}>{glyph}</Text>;
  };

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: theme.ink,
        tabBarInactiveTintColor: theme.muted,
        tabBarLabelStyle: { fontSize: 11, fontWeight: '600' },
        tabBarStyle: { height: 64, paddingTop: 7, paddingBottom: 8, backgroundColor: theme.white },
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Learn', tabBarIcon: icon('◧') }} />
      <Tabs.Screen name="charts" options={{ title: 'Charts', tabBarIcon: icon('◫') }} />
      <Tabs.Screen name="trade" options={{ title: 'Trade', tabBarIcon: icon('⇅') }} />
      <Tabs.Screen name="tools" options={{ title: 'Tools', tabBarIcon: icon('∑') }} />
      <Tabs.Screen name="me" options={{ title: 'Me', tabBarIcon: icon('◉') }} />
    </Tabs>
  );
}