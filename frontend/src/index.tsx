import React from 'react';
import { Panel } from './Panel';
import { views } from '@apache-superset/core';

views.registerView(
  { id: 'byte-genie.superset-genie.ask', name: 'ByteGenie' },
  'sqllab.rightSidebar',
  () => <Panel />,
);
