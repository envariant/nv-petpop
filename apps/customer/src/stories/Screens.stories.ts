// One story per customer screen and overlay, with fixture data from the MSW handlers. The toolbar switches the
// visual direction and the mode (kiosk or app); the viewport menu has kiosk, phone, tablet and desktop sizes.
import type { Decorator, Meta, StoryObj } from '@storybook/svelte';
import type { Component } from 'svelte';
import ScreenStory from './ScreenStory.svelte';
import StoryFrame from './StoryFrame.svelte';
import Ask from '../screens/Ask.svelte';
import StillThere from '../screens/StillThere.svelte';
import Offline from '../screens/Offline.svelte';
import StaffPanel from '../screens/StaffPanel.svelte';
import PhoneResult from '../screens/PhoneResult.svelte';
import { useSession } from '../stores/session.svelte';

// ScreenStory sets the session up (and for the screens from Design on, a composition begun from the library release
// via MSW) and shows the screen; StoryFrame puts every story in the app's frame.
const withFrame: Decorator = (_story, ctx) => ({ Component: StoryFrame, props: { themeName: ctx.globals.theme as string } });

const meta: Meta<typeof ScreenStory> = { title: 'Customer/Screens', component: ScreenStory, decorators: [withFrame] };
export default meta;
type Story = StoryObj<typeof ScreenStory>;

export const Attract: Story = { args: { screen: 'attract' } };
export const Species: Story = { args: { screen: 'species' } };
export const Breed: Story = { args: { screen: 'breed', state: 'dog' } };
export const Design: Story = { args: { screen: 'design', state: 'chosen' } };
export const DesignMarkings: Story = { args: { screen: 'design', state: 'chosen', tab: 'patterns' } };
export const DesignPaint: Story = { args: { screen: 'design', state: 'chosen', tab: 'paint' } };
export const DesignBust: Story = { args: { screen: 'design', state: 'bust' } };
export const DesignExtras: Story = { args: { screen: 'design', state: 'chosen', tab: 'extras' } };
export const Name: Story = { args: { screen: 'name', state: 'chosen' } };
export const Order: Story = { args: { screen: 'order', state: 'chosen', ordered: true } };
export const Contact: Story = { args: { screen: 'contact', state: 'chosen' } };
export const ContactSignedIn: Story = { args: { screen: 'contact', state: 'chosen', signedIn: true } };
export const Account: Story = { args: { screen: 'account', state: 'none' } };
export const AccountSignedIn: Story = { args: { screen: 'account', state: 'none', signedIn: true } };
export const OrderPaying: Story = { args: { screen: 'order', state: 'paying', ordered: true, paying: true } };
export const DesignWithMakeItUnique: Story = { args: { screen: 'design', state: 'bespoke' } };
export const Bespoke: Story = { args: { screen: 'bespoke', state: 'bespoke' } };
export const BespokeAccepted: Story = { args: { screen: 'bespoke', state: 'accepted' } };

const show = (c: Component<any>, props: Record<string, unknown> = {}) => () => ({ Component: c, props });
export const StillThereOverlay: StoryObj = { render: show(StillThere, { seconds: 12 }) };
export const AskOverlay: StoryObj = {
  render: () => {
    useSession().question = { title: 'Start over?', body: 'Your Corgi and everything you changed on it will be gone.', yes: 'Start over', no: 'Keep my figurine', run: () => undefined };
    return { Component: Ask };
  },
};
export const OfflineOverlay: StoryObj = { render: show(Offline) };
export const StaffPanelLocked: StoryObj = { render: show(StaffPanel) };
export const PhoneResultPage: StoryObj = { render: show(PhoneResult, { token: 'mock.demo' }) };
