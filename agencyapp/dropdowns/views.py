from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.renderers import JSONRenderer
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.http import HttpResponse
from django.db.models import Q
from django.core.cache import cache

from agencyapp import models as app_models
from configapp import models as config_models
from .utils import get_approval_dropdown_q

class TblMasterCompanydetailsDropdown(APIView):
    """
    Returns a lightweight list of companies for use in dropdowns.
    Response fields: id, com_name, com_displayname
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':              {'type': 'integer'},
                        'com_name':        {'type': 'string'},
                        'com_displayname': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of companies from TblMasterCompanydetails (id, com_name, com_displayname)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblmastercompanydetails_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblMasterCompanydetails.objects
                .filter(deleted=False)
                .only('id', 'com_name', 'com_displayname')
                .order_by('com_displayname')
            )

            data = [
                {
                    'id': obj.id,
                    'com_name': obj.com_name,
                    'com_displayname': obj.com_displayname,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class CustomerDropdownAPIView(APIView):
    """
    Returns a lightweight dropdown list of active customer companies (cust_supp IN (0, 2)).
    Response format: [{"value": <id>, "label": "<com_name>"}]
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'value': {'type': 'integer'},
                        'label': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of active customer companies (cust_supp IN (0, 2))."
    )
    def get(self, request, *args, **kwargs):
        try:
            companies = list(
                config_models.TblMasterCompanydetails.objects
                .filter(Q(deleted=False) | Q(deleted__isnull=True),cust_supp__in=[0, 2])
                .order_by('com_name')
                .values('id', 'com_name')
            )
            data = [{'value': item['id'], 'label': item['com_name']} for item in companies]
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class SupplierDropdownAPIView(APIView):
    """
    Returns a lightweight dropdown list of active supplier companies (cust_supp IN (1, 2)).
    Response format: [{"value": <id>, "label": "<com_name>"}]
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'value': {'type': 'integer'},
                        'label': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of active supplier companies (cust_supp IN (1, 2))."
    )
    def get(self, request, *args, **kwargs):
        try:
            companies = list(
                config_models.TblMasterCompanydetails.objects
                .filter(Q(deleted=False) | Q(deleted__isnull=True),cust_supp__in=[1, 2])
                .order_by('com_name')
                .values('id', 'com_name')
            )
            data = [{'value': item['id'], 'label': item['com_name']} for item in companies]
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSalesOrganizationDropdown(APIView):
    """
    Returns a lightweight list of sales organizations for use in dropdowns.
    Response fields: id, org_code, org_name
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':       {'type': 'integer'},
                        'org_code': {'type': 'string'},
                        'org_name': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of sales organizations from TblSalesOrganization (id, org_code, org_name)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblsalesorganization_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblSalesOrganization.objects
                .filter(deleted=False)
                .only('id', 'org_code', 'org_name')
                .order_by('org_name')
            )

            data = [
                {
                    'id':       obj.id,
                    'org_code': obj.org_code,
                    'org_name': obj.org_name,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductCategoryDropdown(APIView):
    """
    Returns a lightweight list of product categories for use in dropdowns.
    Response fields: id, pg_code, pg_name, cat_code, cat_name, cat_description
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':              {'type': 'integer'},
                        'pg_code':         {'type': 'string'},
                        'pg_name':         {'type': 'string'},
                        'cat_code':        {'type': 'number'},
                        'cat_name':        {'type': 'string'},
                        'cat_description': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of product categories from TblProductCategory (id, pg_code, pg_name, cat_code, cat_name, cat_description)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblproductcategory_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblProductCategory.objects
                .filter(deleted=False)
                .only('id', 'pg_code', 'pg_name', 'cat_code', 'cat_name', 'cat_description')
                .order_by('cat_name')
            )

            data = [
                {
                    'id':              obj.id,
                    'pg_code':         obj.pg_code,
                    'pg_name':         obj.pg_name,
                    'cat_code':        float(obj.cat_code) if obj.cat_code is not None else None,
                    'cat_name':        obj.cat_name,
                    'cat_description': obj.cat_description,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductgroupDropdown(APIView):
    """
    Returns a lightweight list of product groups for use in dropdowns.
    Can be filtered by pg_parent_id (Product Category ID).
    Response fields: id, pg_code, pg_name
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='pg_parent_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the Product Category (pg_parent_id)"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':       {'type': 'integer'},
                        'pg_code':  {'type': 'string'},
                        'pg_name':  {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of product groups from TblProductgroup filtered by pg_parent_id (id, pg_code, pg_name)."
    )
    def get(self, request, *args, **kwargs):
        try:
            pg_parent_id = request.query_params.get('pg_parent_id')
            refresh = request.query_params.get('refresh', '').lower() in ['true', '1']

            cache_key = f"tblproductgroup_dropdown_{pg_parent_id}" if pg_parent_id else "tblproductgroup_dropdown_all"
            if not refresh:
                cached_data = cache.get(cache_key)
                if cached_data:
                    return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblProductgroup.objects
                .filter(deleted=False)
                .only('id', 'pg_code', 'pg_name')
                .order_by('pg_name')
            )

            if pg_parent_id:
                queryset = queryset.filter(pg_parent_id=pg_parent_id)

            data = [
                {
                    'id': obj.id,
                    'pg_code': obj.pg_code,
                    'pg_name': obj.pg_name,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            if data:
                cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductMasterDropdown(APIView):
    """
    Returns a lightweight product list for use in dropdowns.
    Can be filtered by p_subcategory_id (Product Group ID).
    Response fields: id, p_article_no, p_name, p_description,
                     p_packing_quantity, p_uom (id + uom_name), p_packing_quantity_uom
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='p_subcategory_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the Product Group / Subcategory (p_subcategory_id)"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':                    {'type': 'integer'},
                        'p_article_no':          {'type': 'string'},
                        'p_name':                {'type': 'string'},
                        'p_description':         {'type': 'string'},
                        'p_packing_quantity':    {'type': 'number'},
                        'p_uom':                 {
                            'type': 'object',
                            'properties': {
                                'id':       {'type': 'integer'},
                                'uom_name': {'type': 'string'},
                            }
                        },
                        'p_packing_quantity_uom': {'type': 'string'},
                        'p_category': {
                            'type': 'object',
                            'properties': {
                                'id':       {'type': 'integer'},
                                'cat_name': {'type': 'string'},
                            }
                        },
                        'p_subcategory': {
                            'type': 'object',
                            'properties': {
                                'id':       {'type': 'integer'},
                                'pg_name':  {'type': 'string'},
                            }
                        },
                    }
                }
            }
        },
        description=(
            "Dropdown list of products from TblProductMaster "
            "optionally filtered by p_subcategory_id (id, p_article_no, p_name, p_description, p_packing_quantity, p_uom, p_packing_quantity_uom, p_category, p_subcategory)."
        )
    )
    def get(self, request, *args, **kwargs):
        try:
            p_subcategory_id = request.query_params.get('p_subcategory_id')

            cache_key = f"tblproductmaster_dropdown_{p_subcategory_id}" if p_subcategory_id else "tblproductmaster_dropdown_all"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblProductMaster.objects
                .select_related('p_uom', 'p_category_id', 'p_subcategory_id')
                .filter(deleted=False)
                .only(
                    'id', 'p_article_no', 'p_name', 'p_description',
                    'p_packing_quantity', 'p_packing_quantity_uom',
                    'p_quality_standard',
                    'p_uom__id', 'p_uom__uom_name',
                    'p_category_id__id', 'p_category_id__cat_name',
                    'p_subcategory_id__id', 'p_subcategory_id__pg_name',
                )
                .order_by('p_name')
            )

            if p_subcategory_id:
                queryset = queryset.filter(p_subcategory_id=p_subcategory_id)

            data = [
                {
                    'id':                    obj.id,
                    'p_article_no':          obj.p_article_no,
                    'p_name':                obj.p_name,
                    'p_description':         obj.p_description,
                    'p_packing_quantity':    obj.p_packing_quantity,
                    'p_quality_standard':    obj.p_quality_standard,
                    'p_uom': {
                        'id':       obj.p_uom_id,
                        'uom_name': obj.p_uom.uom_name if obj.p_uom else None,
                    },
                    'p_packing_quantity_uom': obj.p_packing_quantity_uom,
                    'p_category': {
                        'id':       obj.p_category_id_id,
                        'cat_name': obj.p_category_id.cat_name if obj.p_category_id else None,
                    },
                    'p_subcategory': {
                        'id':       obj.p_subcategory_id_id,
                        'pg_name':  obj.p_subcategory_id.pg_name if obj.p_subcategory_id else None,
                    },
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanycontactsDropdown(APIView):
    """
    Returns contacts for a given company (filtered by company_id).
    Query param: company_id (required) — id from TblMasterCompanydetails
    Response fields: id, first_name, last_name
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='company_id',
                type=OpenApiTypes.INT,
                required=True,
                description="ID of the company from TblMasterCompanydetails"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':         {'type': 'integer'},
                        'first_name': {'type': 'string'},
                        'last_name':  {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of contacts filtered by company_id (id, first_name, last_name)."
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id')
            if not company_id:
                return Response({"Error": "company_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            cache_key = f"tblmastercompanycontacts_dropdown_{company_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblMasterCompanycontacts.objects
                .filter(com_id=company_id, deleted=False)
                .only('id', 'first_name', 'last_name')
                .order_by('first_name', 'last_name')
            )

            data = [
                {
                    'id':         obj.id,
                    'first_name': obj.first_name,
                    'last_name':  obj.last_name,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class SupplierContactDropdownAPIView(APIView):
    """
    Returns active supplier contact persons from TblMasterCompanycontacts along with their Supplier Name.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            queryset = (
                config_models.TblMasterCompanycontacts.objects
                .filter(
                    Q(deleted=False) | Q(deleted__isnull=True),
                    Q(com__deleted=False) | Q(com__deleted__isnull=True),
                    com__cust_supp__in=[1, 2],
                )
                .select_related('com')
                .order_by('first_name', 'last_name', 'com__com_name')
            )

            data = []
            for obj in queryset:
                contact_name = f"{(obj.first_name or '').strip()} {(obj.last_name or '').strip()}".strip() or f"Contact #{obj.id}"
                supplier_name = (obj.com.com_name or obj.com.com_displayname or f"Supplier #{obj.com_id}").strip() if obj.com else ""
                email = (obj.email or "").strip()
                label = f"{contact_name} — {supplier_name}"
                if email:
                    label = f"{label} ({email})"
                data.append({
                    'value': str(obj.id),
                    'contact_id': obj.id,
                    'contact_name': contact_name,
                    'supplier_id': obj.com_id,
                    'supplier_name': supplier_name,
                    'email': email,
                    'job_title': (obj.job_title or "").strip(),
                    'label': label,
                })

            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AuthUserDropdown(APIView):
    """
    Returns a lightweight user list for use in dropdowns.
    Response fields: id, display_name, designation, user_code
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':           {'type': 'integer'},
                        'display_name': {'type': 'string'},
                        'designation':  {'type': 'string'},
                        'user_code':    {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of users from auth_user (id, display_name, designation, user_code)."
    )
    def get(self, request, *args, **kwargs):
        try:
            from django.contrib.auth import get_user_model
            UserModel = get_user_model()

            cache_key = "auth_user_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                UserModel.objects
                .filter(deleted=False, is_active=True)
                .only('id', 'display_name', 'first_name', 'username', 'designation', 'user_code')
                .order_by('first_name', 'display_name')
            )

            data = [
                {
                    'id':           obj.id,
                    'display_name': obj.display_name or obj.first_name or obj.username,
                    'designation':  obj.designation,
                    'user_code':    obj.user_code,
                    'org_type': obj.user_module,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductcatalogMasterDropdown(APIView):
    """
    Returns a lightweight product catalogue list for use in dropdowns.
    Response fields: id, pc_code, pc_name, pc_description, pc_catalogue_code, validity_date
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':                 {'type': 'integer'},
                        'pc_code':            {'type': 'string'},
                        'pc_name':            {'type': 'string'},
                        'pc_description':     {'type': 'string'},
                        'pc_catalogue_code':  {'type': 'string'},
                        'validity_date':      {'type': 'string', 'format': 'date-time'},
                    }
                }
            }
        },
        description=(
            "Dropdown list from TblProductcatalogMaster "
            "(id, pc_code, pc_name, pc_description, pc_catalogue_code, validity_date)."
        )
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblproductcatalogmaster_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblProductcatalogMaster.objects
                .filter(deleted=False)
                .only('id', 'pc_code', 'pc_name', 'pc_description', 'pc_catalogue_code', 'validity_date')
                .order_by('pc_name')
            )

            data = [
                {
                    'id':                obj.id,
                    'pc_code':           obj.pc_code,
                    'pc_name':           obj.pc_name,
                    'pc_description':    obj.pc_description,
                    'pc_catalogue_code': obj.pc_catalogue_code,
                    'validity_date':     obj.validity_date.isoformat() if obj.validity_date else None,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryheaderByCompanyDropdown(APIView):
    """
    Returns Enquiry header records filtered by company_id/customer_id (TblMasterCompanydetails)
    and module_type ('Agency', 'Trading', 'Store' — default 'Agency'), with nested Enquiry details.
    Query params: 
        company_id or customer_id (required) — ID from TblMasterCompanydetails
        module_type (optional) — 'Agency', 'Trading', or 'Store' (default 'Agency')
    Header fields: id, e_code, e_sales_person (id + display_name)
    Detail fields: id, ed_pid, ed_product_id (id + p_name), ed_quantity, ed_description
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='company_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the company from TblMasterCompanydetails"
            ),
            OpenApiParameter(
                name='customer_id',
                type=OpenApiTypes.INT,
                required=False,
                description="Alias for company_id"
            ),
            OpenApiParameter(
                name='module_type',
                type=OpenApiTypes.STR,
                required=False,
                enum=['Agency', 'Trading', 'Store'],
                description="Module type (Agency, Trading, Store). Default: Agency"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':     {'type': 'integer'},
                        'e_code': {'type': 'string'},
                        'e_sales_person': {
                            'type': 'object',
                            'properties': {
                                'id':           {'type': 'integer'},
                                'display_name': {'type': 'string'},
                            }
                        },
                        'details': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'id':             {'type': 'integer'},
                                    'ed_pid':         {'type': 'integer'},
                                    'ed_product_id':  {
                                        'type': 'object',
                                        'properties': {
                                            'id':     {'type': 'integer'},
                                            'p_name': {'type': 'string'},
                                        }
                                    },
                                    'ed_quantity':    {'type': 'number'},
                                    'ed_description': {'type': 'string'},
                                }
                            }
                        }
                    }
                }
            }
        },
        description=(
            "Dropdown: Enquiry headers filtered by company_id/customer_id and module_type, with nested details. "
            "Header: id, e_code, e_sales_person. Detail: id, ed_pid, ed_product_id, ed_quantity, ed_description."
        )
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id') or request.query_params.get('customer_id')
            if not company_id:
                return Response({"Error": "company_id or customer_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            module_type = request.query_params.get('module_type', 'Agency')
            if kwargs.get('default_module'):
                module_type = request.query_params.get('module_type', kwargs['default_module'])

            cache_key = f"enquiryheader_by_company_dropdown_v2_{module_type}_{company_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            from django.db.models import Prefetch

            if True:
                details_qs = app_models.TblEnquirydetails.objects.select_related('ed_product_id').only(
                    'id', 'ed_pid_id', 'ed_quantity', 'ed_description',
                    'ed_product_id__id', 'ed_product_id__p_name',
                )
                headers = (
                    app_models.TblEnquiryheader.objects
                    .select_related('e_sales_person')
                    .prefetch_related(Prefetch('TblEnquiryheaderindetails', queryset=details_qs))
                    .filter(e_customer_id=company_id)
                    .filter(Q(deleted=False) | Q(deleted__isnull=True))
                    .filter(get_approval_dropdown_q())
                    .only('id', 'e_code', 'e_sales_person__id', 'e_sales_person__display_name', 'e_sales_person__first_name', 'e_sales_person__username')
                    .order_by('-id')
                )
                rel_details_attr = 'TblEnquiryheaderindetails'

            data = []
            for header in headers:
                details = []
                raw_details = getattr(header, rel_details_attr).all()
                for d in raw_details:
                    details.append({
                        'id':             d.id,
                        'ed_pid':         d.ed_pid_id,
                        'ed_product_id': {
                            'id':     d.ed_product_id_id,
                            'p_name': d.ed_product_id.p_name if d.ed_product_id else None,
                        },
                        'ed_quantity':    d.ed_quantity,
                        'ed_description': d.ed_description,
                    })
                sp_name = None
                if header.e_sales_person:
                    sp_name = header.e_sales_person.display_name or header.e_sales_person.first_name or header.e_sales_person.username
                data.append({
                    'id':     header.id,
                    'e_code': header.e_code,
                    'e_sales_person': {
                        'id':           header.e_sales_person_id,
                        'display_name': sp_name,
                    },
                    'details': details,
                })

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryDetailsByEnquiryDropdown(APIView):
    """
    Returns full enquiry header and line item details formatted specifically for creating Supplier/Customer Offers.
    Query params:
        enquiry_id or id (required) — Primary key of TblEnquiryheader
        module_type (optional) — 'Agency', 'Trading', or 'Store' (default: 'Agency')
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='enquiry_id', type=OpenApiTypes.INT, required=False, description="Enquiry Header ID"),
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="Alias for enquiry_id"),
            OpenApiParameter(name='module_type', type=OpenApiTypes.STR, required=False, enum=['Agency', 'Trading', 'Store'], description="Module type (Default: Agency)")
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Get full Enquiry details with mapped products and categories for Offer creation"
    )
    def get(self, request, *args, **kwargs):
        try:
            enquiry_id = request.query_params.get('enquiry_id') or request.query_params.get('id')
            if not enquiry_id:
                return Response({"Error": "enquiry_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            module_type = request.query_params.get('module_type', 'Agency')
            cache_key = f"enquiry_details_for_offer_{module_type}_{enquiry_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            enquiry_str = str(enquiry_id).strip()
            lookup_q = Q(pk=int(enquiry_str)) if enquiry_str.isdigit() else Q(e_code__iexact=enquiry_str)
            deleted_q = Q(deleted=False) | Q(deleted__isnull=True)

            header = app_models.TblEnquiryheader.objects.select_related(
                'e_customer_id', 'e_contact_id', 'e_sales_person'
            ).filter(lookup_q & deleted_q).first()
            if not header:
                header = app_models.TblEnquiryheader.objects.select_related(
                    'e_customer_id', 'e_contact_id', 'e_sales_person'
                ).filter(lookup_q).first()
            if not header:
                return Response({"Error": "Enquiry not found."}, status=status.HTTP_404_NOT_FOUND)

            details_qs = app_models.TblEnquirydetails.objects.select_related(
                'ed_product_id', 'ed_product_id__p_category_id', 'ed_product_id__p_subcategory_id', 'ed_product_id__p_uom'
            ).filter(ed_pid=header)

            cust = header.e_customer_id
            contact = header.e_contact_id
            sp = header.e_sales_person

            products_list = []
            for d in details_qs:
                p = d.ed_product_id
                cat = getattr(p, 'p_category_id', None) if p else None
                subcat = getattr(p, 'p_subcategory_id', None) if p else None
                uom = getattr(p, 'p_uom', None) if p else None

                qty = float(d.ed_quantity) if d.ed_quantity is not None else 0.0

                item_obj = {
                    'id': d.id,
                    'product_id': p.id if p else None,
                    'product_code': getattr(p, 'p_code', None) if p else None,
                    'product_name': getattr(p, 'p_name', None) if p else None,
                    'product_article_no': getattr(p, 'p_article_no', None) if p else None,
                    'product_short_name': getattr(p, 'p_short_name', None) if p else None,
                    'category_id': getattr(cat, 'id', None) if cat else None,
                    'category_name': getattr(cat, 'cat_name', None) if cat else (getattr(cat, 'category_name', None) if cat else ''),
                    'subcategory_id': getattr(subcat, 'id', None) if subcat else None,
                    'subcategory_name': getattr(subcat, 'pg_name', None) if subcat else '',
                    'uom_id': getattr(uom, 'id', None) if uom else None,
                    'uom_name': getattr(uom, 'uom_name', None) if uom else '',
                    'quantity': qty,
                    'price': 0.0,
                    'currency_id': None,
                    'description': d.ed_description or '',
                    # Backwards compatibility mappings for all formats:
                    'ed_pid': d.ed_pid_id,
                    'ed_product_id': {
                        'id': p.id if p else None,
                        'p_code': getattr(p, 'p_code', None) if p else None,
                        'p_name': getattr(p, 'p_name', None) if p else None,
                        'category_id': getattr(cat, 'id', None) if cat else None,
                        'category_name': getattr(cat, 'cat_name', None) if cat else '',
                        'p_category_id': {
                            'id': getattr(cat, 'id', None) if cat else None,
                            'cat_name': getattr(cat, 'cat_name', None) if cat else ''
                        } if cat else None,
                        'uom_name': getattr(uom, 'uom_name', None) if uom else ''
                    } if p else None,
                    'ed_quantity': qty,
                    'ed_description': d.ed_description or ''
                }
                products_list.append(item_obj)

            sp_name = (sp.display_name or sp.first_name or sp.username) if sp else None

            data = {
                'id': header.id,
                'enquiry_id': header.id,
                'e_code': header.e_code,
                'e_date': header.e_date.isoformat() if header.e_date else None,
                'e_type': getattr(header, 'e_type', None),
                'customer_id': cust.id if cust else None,
                'customer_name': getattr(cust, 'com_name', None) if cust else None,
                'customer_details': {
                    'id': cust.id,
                    'com_name': getattr(cust, 'com_name', ''),
                    'com_code': getattr(cust, 'com_code', ''),
                    'com_displayname': getattr(cust, 'com_displayname', ''),
                    'com_city': getattr(cust, 'com_city', ''),
                    'com_country': getattr(cust, 'com_country', '')
                } if cust else None,
                'contact_person_id': contact.id if contact else None,
                'contact_details': {
                    'id': contact.id,
                    'contact_name': getattr(contact, 'contact_name', ''),
                    'contact_designation': getattr(contact, 'contact_designation', ''),
                    'contact_mobile': getattr(contact, 'contact_mobile', ''),
                    'contact_email': getattr(contact, 'contact_email', '')
                } if contact else None,
                'sales_person_id': sp.id if sp else None,
                'sales_person_name': sp_name,
                'sales_person_details': {
                    'id': sp.id,
                    'display_name': sp_name,
                    'username': getattr(sp, 'username', '')
                } if sp else None,
                'products': products_list,
                'details': products_list,
                'TblEnquiryheaderindetails': products_list
            }

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblStoredetailsByStoreDropdown(APIView):
    """
    Returns TblStoredetails records filtered by store_id (TblStoremaster),
    with nested product details.
    Query param : store_id (required) — id from TblStoremaster
    Fields : id, sd_sm_id, sd_itemcode (id, p_code, p_name), sd_item_description, sd_uom, sd_opening_stock, sd_opening_rate
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='store_id',
                type=OpenApiTypes.INT,
                required=True,
                description="ID of the store from TblStoremaster"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'sd_sm_id': {'type': 'integer'},
                        'sd_itemcode': {
                            'type': 'object',
                            'properties': {
                                'id':     {'type': 'integer'},
                                'p_code': {'type': 'string'},
                                'p_name': {'type': 'string'},
                            }
                        },
                        'sd_item_description': {'type': 'string'},
                        'sd_uom': {'type': 'string'},
                        'sd_opening_stock': {'type': 'number'},
                        'sd_opening_rate': {'type': 'number'},
                    }
                }
            }
        },
        description="Dropdown: TblStoredetails filtered by store_id (TblStoremaster ID) with product info."
    )
    def get(self, request, *args, **kwargs):
        try:
            store_id = request.query_params.get('store_id')
            if not store_id:
                return Response({"Error": "store_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            cache_key = f"tblstoredetails_by_store_dropdown_{store_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblStoredetails.objects
                .select_related('sd_itemcode')
                .filter(sd_sm_id=store_id)
                .only(
                    'id', 'sd_sm_id_id', 'sd_item_description', 'sd_uom',
                    'sd_opening_stock', 'sd_opening_rate',
                    'sd_itemcode__id', 'sd_itemcode__p_code', 'sd_itemcode__p_name'
                )
                .order_by('sd_item_description')
            )

            data = [
                {
                    'id': obj.id,
                    'sd_sm_id': obj.sd_sm_id_id,
                    'sd_itemcode': {
                        'id': obj.sd_itemcode.id,
                        'p_code': obj.sd_itemcode.p_code,
                        'p_name': obj.sd_itemcode.p_name,
                    } if obj.sd_itemcode else None,
                    'sd_item_description': obj.sd_item_description,
                    'sd_uom': obj.sd_uom,
                    'sd_opening_stock': float(obj.sd_opening_stock) if obj.sd_opening_stock is not None else 0.0,
                    'sd_opening_rate': float(obj.sd_opening_rate) if obj.sd_opening_rate is not None else 0.0,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblCurrencyMasterDropdown(APIView):
    """
    Returns a lightweight currency list for use in dropdowns.
    Response fields: id, currency_code, currency_name
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':            {'type': 'integer'},
                        'currency_code': {'type': 'string'},
                        'currency_name': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list from TblCurrencyMaster (id, currency_code, currency_name)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblcurrencymaster_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblCurrencyMaster.objects
                .filter(deleted=False)
                .only('id', 'currency_code', 'currency_name')
                .order_by('currency_name')
            )

            data = [
                {
                    'id':            obj.id,
                    'currency_code': obj.currency_code,
                    'currency_name': obj.currency_name,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblPaymentTermsDropdown(APIView):
    """
    Returns a lightweight payment terms list for use in dropdowns.
    Response fields: id, pt_code, pt_name, pt_details
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':         {'type': 'integer'},
                        'pt_code':    {'type': 'string'},
                        'pt_name':    {'type': 'string'},
                        'pt_details': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list from TblPaymentTerms (id, pt_code, pt_name, pt_details)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblpaymentterms_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblPaymentTerms.objects
                .filter(deleted=False)
                .only('id', 'pt_code', 'pt_name', 'pt_details')
                .order_by('pt_name')
            )

            data = [
                {
                    'id':         obj.id,
                    'pt_code':    obj.pt_code,
                    'pt_name':    obj.pt_name,
                    'pt_details': obj.pt_details,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterUomDropdown(APIView):
    """
    Returns a lightweight UOM list for use in dropdowns.
    Response fields: id, uom_name
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':       {'type': 'integer'},
                        'uom_name': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list from TblMasterUom (id, uom_name)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblmasteruom_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                config_models.TblMasterUom.objects
                .filter(deleted=False)
                .only('id', 'uom_name')
                .order_by('uom_name')
            )

            data = [
                {
                    'id':       obj.id,
                    'uom_name': obj.uom_name,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class ShipmentDropdownAPIView(APIView):
    """
    Returns shipment dropdown list filtered by order_id, customer_id, and module_type (Agency).
    Response format:
    [
      {
        "id": <shipment_id>,
        "shipment_code": "<shipment_code>"
      }
    ]
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='module_type',
                type=OpenApiTypes.STR,
                required=True,
                enum=['Agency'],
                description="Module type / business type (Agency)"
            ),
            OpenApiParameter(
                name='order_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the sales order (optional)"
            ),
            OpenApiParameter(
                name='customer_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the customer from TblMasterCompanydetails (optional)"
            ),
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':            {'type': 'integer'},
                        'shipment_code': {'type': 'string'},
                    }
                }
            }
        },
        description="Get dropdown list of shipments (ID and code) filtered by order_id, customer_id, and module_type."
    )
    def get(self, request, *args, **kwargs):
        try:
            params = request.query_params
            module_type = params.get('module_type') or params.get('moduleType') or params.get('business_type') or params.get('businessType')
            customer_id = params.get('customer_id') or params.get('customerId')
            order_id = params.get('order_id') or params.get('orderId') or params.get('so_id')

            if not module_type:
                return Response(
                    {"Error": "'module_type' (or 'business_type') query parameter is required (e.g. Agency)."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            module_type = str(module_type).strip().capitalize()
            if module_type != 'Agency':
                return Response(
                    {"Error": "Invalid 'module_type'. Must be 'Agency'."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            c_id = None
            if customer_id and str(customer_id).isdigit():
                c_id = int(customer_id)

            o_id = None
            if order_id and str(order_id).isdigit():
                o_id = int(order_id)

            results = []

            if module_type == 'Agency':
                from agencyapp.models import TblShipmentHeader
                qs = TblShipmentHeader.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)).filter(get_approval_dropdown_q())
                if c_id:
                    qs = qs.filter(
                        Q(s_cust_sup_id=c_id) |
                        Q(s_supplier_id_id=c_id) |
                        Q(s_schedules__sh_order_id__so_cutomer_id_id=c_id) |
                        Q(s_schedules__sh_order_id__so_supplier_id_id=c_id)
                    )
                if o_id:
                    qs = qs.filter(s_schedules__sh_order_id_id=o_id)
                headers = qs.distinct().order_by('-id').values('id', 's_code')[:1000]
                results = [{"id": h['id'], "shipment_code": h['s_code'] or ""} for h in headers]

            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ShipmentDetailDropdownAPIView(APIView):
    """
    Returns order and schedule details (ID and Code) for a selected shipment header.
    Response format:
    [
      {
        "order_id": <order_id>,
        "order_code": "<order_code>",
        "schedule_id": <schedule_id>,
        "schedule_code": "<schedule_code>"
      }
    ]
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='shipment_id',
                type=OpenApiTypes.INT,
                required=True,
                description="ID of the shipment header"
            ),
            OpenApiParameter(
                name='module_type',
                type=OpenApiTypes.STR,
                required=True,
                enum=['Agency'],
                description="Module type"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'order_id':      {'type': 'integer', 'nullable': True},
                        'order_code':    {'type': 'string'},
                        'schedule_id':   {'type': 'integer', 'nullable': True},
                        'schedule_code': {'type': 'string'},
                    }
                }
            }
        },
        description="Get order and schedule details for a selected shipment header."
    )
    def get(self, request, *args, **kwargs):
        try:
            shipment_id = request.query_params.get('shipment_id')
            module_type = request.query_params.get('module_type')

            if not shipment_id or not module_type:
                return Response(
                    {"Error": "Both 'shipment_id' and 'module_type' query parameters are required."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                shipment_id = int(shipment_id)
            except ValueError:
                return Response(
                    {"Error": "'shipment_id' must be an integer."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if module_type != 'Agency':
                return Response(
                    {"Error": "Invalid 'module_type'. Must be 'Agency'."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            results = []

            if module_type == 'Agency':
                from agencyapp.models import TblShipmentHeader, TblShipmentDetails, TblMasterOrder, TblSchedule
                header = TblShipmentHeader.objects.filter(id=shipment_id).filter(get_approval_dropdown_q()).first()
                if header:
                    schedules = list(header.s_schedules.select_related('sh_order_id').all())
                    details = TblShipmentDetails.objects.filter(sd_pid=shipment_id).select_related('sd_schedule_id__sh_order_id')
                    for detail in details:
                        if detail.sd_schedule_id and detail.sd_schedule_id not in schedules:
                            schedules.append(detail.sd_schedule_id)
                    
                    seen_combos = set()
                    for schedule in schedules:
                        order = schedule.sh_order_id if schedule else None
                        combo_key = (order.id if order else None, schedule.id if schedule else None)
                        if combo_key not in seen_combos:
                            seen_combos.add(combo_key)
                            results.append({
                                "order_id": order.id if order else None,
                                "order_code": getattr(order, 'so_code', '') if order else "",
                                "schedule_id": schedule.id if schedule else None,
                                "schedule_code": getattr(schedule, 'sh_code', '') if schedule else "",
                            })

                    if not results:
                        order = None
                        s_ord = getattr(header, 's_order_code', None)
                        ord_id_fallback = None
                        if s_ord is not None:
                            s_ord_str = str(s_ord).strip()
                            if s_ord_str.isdigit():
                                ord_id_fallback = int(s_ord_str)
                                order = TblMasterOrder.objects.filter(Q(id=ord_id_fallback) | Q(so_code=s_ord_str)).filter(Q(deleted=False) | Q(deleted__isnull=True)).first()
                                if not order:
                                    order = TblMasterOrder.objects.filter(Q(id=ord_id_fallback) | Q(so_code=s_ord_str)).first()
                            else:
                                order = TblMasterOrder.objects.filter(so_code=s_ord_str).filter(Q(deleted=False) | Q(deleted__isnull=True)).first()
                                if not order:
                                    order = TblMasterOrder.objects.filter(so_code=s_ord_str).first()
                        
                        schedule = None
                        s_sch = getattr(header, 's_schedule_id', None)
                        sch_id_fallback = None
                        if s_sch is not None:
                            s_sch_str = str(s_sch).strip()
                            if s_sch_str.isdigit():
                                sch_id_fallback = int(s_sch_str)
                                schedule = TblSchedule.objects.filter(Q(id=sch_id_fallback) | Q(sh_code=s_sch_str)).filter(Q(deleted=False) | Q(deleted__isnull=True)).first()
                                if not schedule:
                                    schedule = TblSchedule.objects.filter(Q(id=sch_id_fallback) | Q(sh_code=s_sch_str)).first()
                            else:
                                schedule = TblSchedule.objects.filter(sh_code=s_sch_str).filter(Q(deleted=False) | Q(deleted__isnull=True)).first()
                                if not schedule:
                                    schedule = TblSchedule.objects.filter(sh_code=s_sch_str).first()

                        if order or schedule or s_ord is not None or s_sch is not None:
                            final_order_id = order.id if order else ord_id_fallback
                            final_order_code = (order.so_code if order else None) or str(s_ord or "")
                            final_schedule_id = schedule.id if schedule else sch_id_fallback
                            final_schedule_code = (schedule.sh_code if schedule else None) or str(s_sch or "")
                            results.append({
                                "order_id": final_order_id,
                                "order_code": final_order_code,
                                "schedule_id": final_schedule_id,
                                "schedule_code": final_schedule_code,
                            })

            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class CustomerOrderDropdownAPIView(APIView):
    """
    Returns a list of Agency Orders (TblMasterOrder) for a given customer for dropdowns.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='customer_id',
                type=OpenApiTypes.INT,
                required=False,
                description="ID of the customer"
            )
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, *args, **kwargs):
        try:
            customer_id = request.query_params.get('customer_id')

            cache_key = f"customer_orders_dropdown_v2_{customer_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            orders = app_models.TblMasterOrder.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).filter(get_approval_dropdown_q())
            if customer_id:
                orders = orders.filter(so_cutomer_id=customer_id)

            orders = orders.prefetch_related(
                'agen_trad_po_idFROMTblMasterOrder__product_id',
                'agen_trad_po_idFROMTblMasterOrder__category_id',
                'agen_trad_po_idFROMTblMasterOrder__SH_OrderDetailID_inTblOrderDetails'
            ).order_by('-id')

            from agencyapp import serializers as app_serializers
            serializer = app_serializers.TblMasterOrderSerializer(orders, many=True)
            response_data = JSONRenderer().render({'results': serializer.data})
            cache.set(cache_key, response_data, 60 * 5)
            
            return HttpResponse(response_data, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblMasterOrderDropdown(APIView):
    """
    Returns a lightweight dropdown list of Agency Master Orders (id, so_code, order_code).
    Supports optional filtering by customer_id and supplier_id.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False, description="Filter orders by customer ID"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, required=False, description="Filter orders by supplier ID"),
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':         {'type': 'integer'},
                        'so_code':    {'type': 'string'},
                        'order_code': {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of Agency Orders from TblMasterOrder (id, so_code)."
    )
    def get(self, request, *args, **kwargs):
        try:
            customer_id = request.query_params.get('customer_id')
            supplier_id = request.query_params.get('supplier_id')

            cache_key = f"tblmasterorder_dropdown_v2_cust_{customer_id}_supp_{supplier_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblMasterOrder.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).filter(get_approval_dropdown_q())

            if customer_id:
                queryset = queryset.filter(so_cutomer_id=customer_id)
            if supplier_id:
                queryset = queryset.filter(so_supplier_id=supplier_id)

            queryset = queryset.only('id', 'so_code', 'so_order_date').order_by('-id')

            data = [
                {
                    'id':         obj.id,
                    'so_code':    obj.so_code or "",
                    'order_code': obj.so_code or "",
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 300)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class InvoiceDropdownAPIView(APIView):
    """
    Returns invoice dropdown list filtered by customer_id (optional) and module_type (Agency).
    Response format:
    [
      {
        "id": <invoice_id>,
        "invoice_code": "<invoice_code>"
      }
    ]
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='customer_id',
                type=OpenApiTypes.INT,
                required=False,
                description="Optional ID of the customer from TblMasterCompanydetails"
            ),
            OpenApiParameter(
                name='module_type',
                type=OpenApiTypes.STR,
                required=True,
                enum=['Agency'],
                description="Module type"
            )
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':           {'type': 'integer'},
                        'invoice_code': {'type': 'string'},
                    }
                }
            }
        },
        description="Get dropdown list of invoices (ID and code) for a module type and optional customer."
    )
    def get(self, request, *args, **kwargs):
        try:
            customer_id = request.query_params.get('customer_id')
            module_type = request.query_params.get('module_type')

            if not module_type:
                return Response(
                    {"Error": "'module_type' query parameter is required."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            parsed_customer_id = None
            if customer_id is not None and str(customer_id).strip() != "":
                try:
                    parsed_customer_id = int(customer_id)
                except ValueError:
                    return Response(
                        {"Error": "'customer_id' must be an integer."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            if module_type != 'Agency':
                return Response(
                    {"Error": "Invalid 'module_type'. Must be 'Agency'."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            results = []

            if module_type == 'Agency':
                from agencyapp.models import TblGeneratedebitnote
                qs = TblGeneratedebitnote.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)).filter(get_approval_dropdown_q())
                if parsed_customer_id is not None:
                    qs = qs.filter(
                        Q(dn_shipment_id__s_cust_sup_id=parsed_customer_id) |
                        Q(dn_shipment_id__s_supplier_id_id=parsed_customer_id)
                    )
                invoices = (
                    qs.distinct()
                    .order_by('-id')
                    .values('id', 'dn_code')
                )
                results = [{"id": inv['id'], "invoice_code": inv['dn_code'] or ""} for inv in invoices]

            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class CustomerOfferDropdownAPIView(APIView):
    """
    Returns Customer Offer (Quotation) dropdown list filtered by customer_id (TblMasterCompanydetails)
    and module_type ('Agency' — default 'Agency').
    Query params: 
        customer_id or company_id (required) — ID from TblMasterCompanydetails
        module_type (optional) — 'Agency' (default 'Agency')
    Response fields: id, q_code, offer_code, q_date, q_total_value
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False, description="ID of the customer/company"),
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=False, description="Alias for customer_id"),
            OpenApiParameter(name='module_type', type=OpenApiTypes.STR, required=False, enum=['Agency'], description="Module type (Default: Agency)"),
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'q_code': {'type': 'string'},
                        'offer_code': {'type': 'string'},
                        'q_date': {'type': 'string'},
                        'q_total_value': {'type': 'number'},
                    }
                }
            }
        },
        description="Lightweight dropdown list of Customer Offers (Quotations) filtered by customer_id and module_type."
    )
    def get(self, request, *args, **kwargs):
        try:
            customer_id = request.query_params.get('customer_id') or request.query_params.get('company_id')
            if not customer_id:
                return Response({"Error": "customer_id or company_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            module_type = request.query_params.get('module_type', 'Agency')
            if kwargs.get('default_module'):
                module_type = request.query_params.get('module_type', kwargs['default_module'])

            if module_type != 'Agency':
                return Response(
                    {"Error": "Invalid 'module_type'. Must be 'Agency'."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            cache_key = f"customer_offer_dropdown_v2_{module_type}_{customer_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            quotations = (
                app_models.TblQuotationheader.objects
                .filter(q_customer_id=customer_id)
                .filter(Q(deleted=False) | Q(deleted__isnull=True))
                .filter(get_approval_dropdown_q())
                .only('id', 'q_code', 'q_date', 'q_total_value')
                .order_by('-id')
            )

            data = [
                {
                    'id': item.id,
                    'q_code': item.q_code or "",
                    'offer_code': item.q_code or "",
                    'q_date': item.q_date.isoformat() if item.q_date else None,
                    'q_total_value': item.q_total_value,
                }
                for item in quotations
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 300)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class ScheduleDropdownAPIView(APIView):
    """
    Returns dropdown list of schedules filtered by module_type (Agency) and optional customer_id / order_id.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='module_type', type=OpenApiTypes.STR, required=False, enum=['Agency']),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, *args, **kwargs):
        try:
            module_type = request.query_params.get('module_type', 'Agency')
            customer_id = request.query_params.get('customer_id')
            order_id = request.query_params.get('order_id')

            results = []
            qs = app_models.TblSchedule.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)).filter(get_approval_dropdown_q())
            if customer_id:
                qs = qs.filter(sh_customer_id=customer_id)
            if order_id:
                qs = qs.filter(sh_order_id=order_id)
            qs = qs.only('id', 'sh_code', 'sh_order_id').order_by('-id')[:100]
            results = [
                {
                    'id': s.id,
                    'schedule_code': s.sh_code or f"SCH-{s.id}",
                    'code': s.sh_code or f"SCH-{s.id}",
                    'order_id': getattr(s, 'sh_order_id_id', None) or (s.sh_order_id.id if getattr(s, 'sh_order_id', None) else None),
                }
                for s in qs
            ]

            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class SupplierOfferDropdownAPIView(APIView):
    """
    Returns dropdown list of Supplier Offers (TblOffersMaster) filtered by supplier_id (optional),
    module_type ('Agency' - default 'Agency'), and approval eligibility:
      - approvalflow = false (or null): eligible unless status is REJECTED or CANCELLED
      - approvalflow = true: eligible only if approvalstatus == 'APPROVED'
      - when approvalflow = true, never shows PENDING, REJECTED, CANCELLED
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, required=False, description="Filter offers by supplier ID (TblMasterCompanydetails)"),
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=False, description="Alias for supplier_id"),
            OpenApiParameter(name='module_type', type=OpenApiTypes.STR, required=False, enum=['Agency'], description="Module type (Default: Agency)"),
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Dropdown list of Supplier Offers filtered by supplier and approval eligibility."
    )
    def get(self, request, *args, **kwargs):
        try:
            supplier_id = request.query_params.get('supplier_id') or request.query_params.get('company_id')
            module_type = request.query_params.get('module_type', 'Agency')

            if module_type != 'Agency':
                return Response(
                    {"Error": "Invalid 'module_type'. Must be 'Agency'."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            cache_key = f"supplier_offer_dropdown_v2_{module_type}_{supplier_id}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblOffersMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)).filter(get_approval_dropdown_q())
            if supplier_id:
                qs = qs.filter(com_id=supplier_id)
            offers = qs.select_related('com_id').only('id', 'offer_code', 'offer_no', 'com_id__com_displayname', 'com_id__com_name').order_by('-id')[:200]

            results = [
                {
                    'id': obj.id,
                    'offer_code': obj.offer_code or f"OFFER-{obj.id}",
                    'offer_no': getattr(obj, 'offer_no', None),
                    'supplier_name': getattr(getattr(obj, 'com_id', None), 'com_displayname', '') or getattr(getattr(obj, 'com_id', None), 'com_name', ''),
                }
                for obj in offers
            ]

            output = JSONRenderer().render(results)
            cache.set(cache_key, output, 300)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)



