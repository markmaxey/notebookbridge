Name:           notebookbridge
Version:        3.10.0
Release:        1%{?dist}
Summary:        Universal Knowledge Ingestion Software Factory CLI & Library

License:        MIT
URL:            https://github.com/markmaxey/notebookbridge
Source0:        notebookbridge-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  python3-pip
Requires:       python3 >= 3.11
Requires:       tesseract

%description
NotebookBridge is a universal knowledge ingestion software factory CLI and library
providing zero-PII ingestion, media extraction, multimodal audio studio synthesis,
and multi-backend integration for Google NotebookLM, AnythingLLM, and local RAG engines.

%prep
%autosetup -n notebookbridge-%{version}

%build
%py3_build

%install
%py3_install

%files
%doc README.md
/usr/bin/notebookbridge
/usr/bin/notebooklm
%{python3_sitelib}/notebookbridge/
%{python3_sitelib}/notebooklm/
%{python3_sitelib}/notebookbridge-*.egg-info/

%changelog
* Sat Dec 12 2026 Mark Maxey <markmaxey@verizon.net> - 2.9.0-1
- Release version 2.9.0 with native RPM packaging support
