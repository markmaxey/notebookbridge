name: Feature Request
description: Propose an enhancement or new feature
labels: ["enhancement"]
body:
  - type: textarea
    id: feature_description
    attributes:
      label: Feature Description
      description: What feature would you like to see added?
    validations:
      required: true
  - type: textarea
    id: motivation
    attributes:
      label: Motivation & Value
      description: Why would this feature be useful to you or other users?
    validations:
      required: true
