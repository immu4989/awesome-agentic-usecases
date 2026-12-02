"""Bounded native YAML intake using an explicitly installed, pinned optional parser."""

from copy import deepcopy
import importlib
import re


VERSION = '6.0.4'
MAX_BYTES = 500_000


class OpenACRDependencyError(ValueError):
    pass


def parse_yaml(raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ValueError('openacr_yaml_size_invalid')
    try:
        yaml = importlib.import_module('yaml')
    except ImportError as exc:
        raise OpenACRDependencyError('openacr_requires_explicit_optional_parser_installation') from exc
    if getattr(yaml, '__version__', None) != VERSION:
        raise OpenACRDependencyError('openacr_parser_version_not_supported')

    class Loader(yaml.SafeLoader):
        pass

    # YAML 1.1 yes/no/on/off must not become booleans; dates remain opaque strings.
    Loader.yaml_implicit_resolvers = deepcopy(Loader.yaml_implicit_resolvers)
    for key, rules in Loader.yaml_implicit_resolvers.items():
        Loader.yaml_implicit_resolvers[key] = [(tag, regex) for tag, regex in rules
                                              if tag not in ('tag:yaml.org,2002:bool', 'tag:yaml.org,2002:timestamp')]
    Loader.add_implicit_resolver('tag:yaml.org,2002:bool', re.compile(r'^(?:true|True|TRUE|false|False|FALSE)$'), list('tTfF'))

    def mapping(loader, node):
        result = {}
        for key_node, value_node in node.value:
            if key_node.tag != 'tag:yaml.org,2002:str' or key_node.value == '<<':
                raise ValueError('openacr_yaml_string_keys_only_no_merge')
            key = loader.construct_object(key_node)
            if key in result:
                raise ValueError('openacr_yaml_duplicate_key')
            result[key] = loader.construct_object(value_node)
        return result

    Loader.add_constructor('tag:yaml.org,2002:map', mapping)
    try:
        source = raw.decode('utf-8')
        documents = depth = nodes = 0
        for event in yaml.parse(source, Loader=Loader):
            if isinstance(event, yaml.events.DocumentStartEvent):
                documents += 1
                if documents != 1 or event.version is not None or event.tags:
                    raise ValueError('openacr_yaml_document_or_directive_invalid')
            if (isinstance(event, yaml.events.AliasEvent) or getattr(event, 'anchor', None) is not None
                    or getattr(event, 'tag', None) is not None):
                raise ValueError('openacr_yaml_tags_anchors_aliases_forbidden')
            if isinstance(event, (yaml.events.MappingStartEvent, yaml.events.SequenceStartEvent)):
                depth += 1
            if isinstance(event, (yaml.events.MappingEndEvent, yaml.events.SequenceEndEvent)):
                depth -= 1
            nodes += 1
            if depth > 40 or nodes > 40_000:
                raise ValueError('openacr_yaml_complexity_exceeded')
        if documents != 1:
            raise ValueError('openacr_yaml_one_document_required')
        value = yaml.load(source, Loader=Loader)
    except (yaml.YAMLError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError('openacr_yaml_invalid') from exc
    if not isinstance(value, dict):
        raise ValueError('openacr_yaml_mapping_required')
    return value
