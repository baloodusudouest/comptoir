import { mount } from 'svelte'
import '@fontsource/league-gothic/latin-400.css'
import '@fontsource/league-gothic/latin-ext-400.css'
import '@fontsource-variable/figtree'
import '@fontsource/courier-prime/latin-400.css'
import '@fontsource/courier-prime/latin-700.css'
import './invites.css'
import Invites from './Invites.svelte'

export default mount(Invites, { target: document.getElementById('app') })
