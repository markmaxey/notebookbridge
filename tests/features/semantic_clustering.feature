Feature: Semantic Topic Clustering Pipeline
  As a document processing pipeline
  I want to cluster SourceDocuments based on TF-IDF semantic vector similarity
  So that related documents are grouped into TopicCluster sub-bundles for NotebookLM ingestion

  Scenario: Grouping semantically related documents into a topic cluster
    Given a list of documents about Python programming and software engineering
    When the SemanticClusteringEngine clusters the documents with threshold 0.3
    Then all related Python documents should be grouped into a single TopicCluster sub-bundle

  Scenario: Separating semantically distinct documents into separate clusters
    Given a document about Python web development and a document about Italian baking recipes
    When the SemanticClusteringEngine clusters the documents with default threshold 0.3
    Then the documents should be split into 2 distinct TopicClusters

  Scenario: Customizing similarity threshold for tight clustering
    Given a set of documents with mild topical overlap
    When the SemanticClusteringEngine clusters the documents with a high threshold of 0.8
    Then the documents should be split into multiple smaller TopicClusters

  Scenario: Handling empty document input
    Given an empty list of source documents for clustering
    When the SemanticClusteringEngine clusters the empty list
    Then no TopicCluster sub-bundles should be returned

  Scenario: Computing similarity score between two documents
    Given a document about Machine Learning algorithms and another document about Deep Learning models
    When computing pairwise TF-IDF vector similarity between the two documents
    Then the calculated similarity score should be greater than 0.0
