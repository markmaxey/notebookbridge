Feature: Layer 11.4 Visual Bookmark Importer & Setup Wizard

  Scenario: Parse Netscape HTML browser bookmarks
    Given a BookmarkImporter instance
    When parsing Netscape HTML bookmark content:
      """
      <!DOCTYPE NETSCAPE-Bookmark-file-1>
      <DL><p>
          <DT><H3>Research Papers</H3>
          <DL><p>
              <DT><A HREF="https://arxiv.org/abs/2106.00001">Attention Is All You Need Paper</A>
          </DL><p>
          <DT><A HREF="https://example.org/docs">General Documentation</A>
      </DL><p>
      """
    Then it should extract 2 bookmarks
    And the first bookmark title should be "Attention Is All You Need Paper"
    And the first bookmark URL should be "https://arxiv.org/abs/2106.00001"
    And the first bookmark folder should be "Research Papers"

  Scenario: Parse Chrome JSON browser bookmarks
    Given a BookmarkImporter instance
    When parsing Chrome JSON bookmark content:
      """
      {
        "roots": {
          "bookmark_bar": {
            "name": "Bookmark Bar",
            "children": [
              {
                "name": "Python Documentation",
                "type": "url",
                "url": "https://docs.python.org/3/"
              },
              {
                "name": "Machine Learning",
                "type": "folder",
                "children": [
                  {
                    "name": "PyTorch",
                    "type": "url",
                    "url": "https://pytorch.org"
                  }
                ]
              }
            ]
          }
        }
      }
      """
    Then it should extract 2 bookmarks
    And the list of extracted bookmark URLs should contain "https://docs.python.org/3/"
    And the list of extracted bookmark URLs should contain "https://pytorch.org"

  Scenario: Visual Setup Wizard non-technical guidance and bookmark ingestion workflow
    Given a new VisualSetupWizard instance
    When requesting instructions for current step "WELCOME"
    Then the step instructions should mention "Welcome to NotebookBridge!"
    When advancing the visual wizard to account credentials step
    And updating account credentials with email "user@example.com" and name "Alice"
    And importing HTML bookmark "https://example.com/guide" with title "User Guide"
    And queuing imported bookmarks
    Then the queued URLs list should contain "https://example.com/guide"
    And the queued count should be 1
